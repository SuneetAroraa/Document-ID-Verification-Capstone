"""Run the imported phase functions and record stage decisions."""
import logging
from io import BytesIO

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from catalogue_phase.image_catalogue import read_image_metadata
from scanner_phase.app import scan_image
from extractor_phase.detection import detect_and_crop
from extractor_phase.ocr import read_boxes
from extractor_phase.parse import extract

from .templates import ID_FIELDS, classify, extract_lease, validate


MAX_BYTES = 12 * 1024 * 1024
MAX_PIXELS = 18_000_000
PREVIEW_EDGE = 1000
OCR_EDGE = 1500
LOGGER = logging.getLogger(__name__)


class InputError(ValueError):
    pass


def decode(contents):
    try:
        with Image.open(BytesIO(contents)) as image:
            if image.format not in {"JPEG", "PNG", "TIFF"}:
                raise InputError("Upload a JPEG, PNG, or single-page TIFF image.")
            if image.width * image.height > MAX_PIXELS or min(image.size) < 32:
                raise InputError("Image dimensions are outside the supported range.")
            if image.n_frames != 1:
                raise InputError("Upload one page per file.")
            metadata = read_image_metadata(contents)
            rgb = ImageOps.exif_transpose(image).convert("RGB")
            rgb.thumbnail((OCR_EDGE, OCR_EDGE))
            return cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR), metadata
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise InputError("The upload could not be decoded as an image.") from None


def fit(image, edge):
    height, width = image.shape[:2]
    ratio = edge / max(width, height)
    if ratio >= 1:
        return image
    return cv2.resize(image, (max(1, round(width * ratio)), max(1, round(height * ratio))),
                      interpolation=cv2.INTER_AREA)


def rank(extraction):
    fields, confidence = extraction
    return sum(bool(value) for value in fields.values()), sum(confidence.values())


def parse_document(kind, boxes, height):
    if kind == "rental_agreement":
        return extract_lease(boxes, height)
    extracted = extract(boxes, height, trace_path=None)
    return {key: getattr(extracted, key) for key in ID_FIELDS}, extracted.confidence_scores


def process(store, job_id, contents, reader):
    store.start(job_id)
    stage = "intake"

    def started(name, **inputs):
        store.event(job_id, name, "started", {"inputs": inputs})
        return name

    def complete(**outputs):
        store.event(job_id, stage, "completed", {"outputs": outputs})

    try:
        stage = started("intake", bytes=len(contents))
        source, metadata = decode(contents)
        complete(format=metadata["format"], width=metadata["width"], height=metadata["height"])

        stage = started("classification", source="intake")
        raw_boxes = read_boxes(source, reader, canvas_size=800)
        document_type = classify(raw_boxes)
        if document_type is None:
            raise InputError("Supported documents are an identity card or a rental agreement.")
        complete(document_type=document_type, text_blocks=len(raw_boxes))

        stage = started("preprocessing", source="intake")
        scanned = scan_image(source)
        method = "perspective_scan"
        if scanned is None:
            scanned = scan_image(source, already_cropped=True)
            method = "full_frame_scan"
        complete(method=method, width=scanned.shape[1], height=scanned.shape[0])

        stage = started("extraction", source="preprocessing", template=document_type)
        crop = fit(detect_and_crop(None, scanned, trace_path=None, prepared=True), OCR_EDGE)
        clean_boxes = read_boxes(crop, reader)
        candidates = [
            ("cleaned", parse_document(document_type, clean_boxes, crop.shape[0])),
            ("original", parse_document(document_type, raw_boxes, source.shape[0])),
        ]
        variant, (fields, confidence) = max(candidates, key=lambda item: rank(item[1]))
        complete(
            variant=variant, cleaned_text_blocks=len(clean_boxes),
            fields_found=[key for key, value in fields.items() if value],
            confidence=confidence,
        )

        stage = started("validation", source="extraction", template=document_type)
        flags = validate(document_type, fields, confidence)
        complete(flags=flags, decision="flagged" if flags else "passed")
        success, preview = cv2.imencode(".png", fit(source, PREVIEW_EDGE))
        store.pending(
            job_id, document_type,
            {"fields": fields, "confidence": confidence, "flags": flags},
            preview.tobytes() if success else None,
        )
    except InputError as exc:
        store.fail(job_id, stage, str(exc))
    except Exception as exc:
        LOGGER.error("Job %s failed at %s (%s)", job_id, stage, type(exc).__name__)
        store.fail(job_id, stage, "The processing stage failed. Try a clearer image.")
