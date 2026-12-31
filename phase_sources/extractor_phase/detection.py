import os

import cv2

if __package__:
    from .clean import clean_image, detectwarp_image
    from .trace_logging import log
else:
    from clean import clean_image, detectwarp_image
    from trace_logging import log


def detect_and_crop(model, image_path, trace_path="trace.jsonl", *, prepared=False):
    """Return the cleaned crop. A verified scan can be passed as an array."""
    image = (
        cv2.imread(os.fspath(image_path))
        if isinstance(image_path, (str, os.PathLike)) else image_path
    )
    if image is None or image.size == 0:
        log(trace_path, "detection", {"method": "none", "error": "invalid image"})
        return None
    if prepared:
        log(trace_path, "detection", {"method": "scanner", "box_found": True})
        return image

    best = None
    if model is not None:
        height, width = image.shape[:2]
        for result in model(image, verbose=False):
            for box in result.boxes:
                confidence = float(box.conf[0].item())
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(width, x2), min(height, y2)
                if x2 > x1 and y2 > y1 and (best is None or confidence > best[0]):
                    best = confidence, (x1, y1, x2, y2)

    if best is not None:
        confidence, (x1, y1, x2, y2) = best
        cropped = cv2.resize(image[y1:y2, x1:x2], None, fx=2, fy=2)
        log(trace_path, "detection", {
            "method": "yolo", "box_found": True, "confidence": confidence, "box": best[1]
        })
        return clean_image(cropped)

    warped = detectwarp_image(image)
    if warped is not None:
        log(trace_path, "detection", {"method": "warp_fallback", "box_found": True})
        return clean_image(warped)

    log(trace_path, "detection", {"method": "none", "error": "document not detected"})
    return None
