"""Capstone document classification, lease extraction, and validation."""
from datetime import date
import re
import unicodedata

from extractor_phase.parse import group_into_rows, parse_date_str


ID_FIELDS = ("name", "id_number", "date_of_birth", "date_of_issue", "expiry_date")
LEASE_FIELDS = {
    "landlord": "landlord",
    "tenant": "tenant",
    "property_address": r"property\s+address",
    "lease_start": r"lease\s+start(?:\s+date)?",
    "lease_end": r"lease\s+end(?:\s+date)?",
}


def plain(text):
    return "".join(
        char for char in unicodedata.normalize("NFKD", text.lower())
        if not unicodedata.combining(char)
    )


def classify(boxes):
    text = plain(" ".join(box[1] for box in boxes))
    if re.search(r"\b(?:rental|lease)\s+agreement\b", text) or (
        "landlord" in text and "tenant" in text and "lease" in text
    ):
        return "rental_agreement"
    if re.search(r"\b(?:identity\s*card|identitetit|leternjoftim)\b", text) or (
        ("surname" in text or "mbiemri" in text)
        and ("birth" in text or "lindjes" in text)
        and ("personal" in text or "nationality" in text or "shtetesia" in text)
    ):
        return "id_card"
    return None


def extract_lease(boxes, height):
    fields = dict.fromkeys(LEASE_FIELDS)
    confidence = {}
    for _, text, score in group_into_rows(boxes, max(8, round(height * 0.012))):
        for field, label in LEASE_FIELDS.items():
            match = re.fullmatch(rf"\s*{label}\s*[:;]?\s+(.+)", text, re.IGNORECASE)
            if match and score > confidence.get(field, 0):
                fields[field] = match[1].strip()
                confidence[field] = score
    return fields, confidence


def lease_date(value):
    normalized = re.sub(r"\s+", "", value).replace("/", "-")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", normalized):
        return None
    try:
        return date.fromisoformat(normalized)
    except ValueError:
        return None


def id_date(value):
    parsed = parse_date_str(value)
    return parsed.date() if parsed else None


def validate(document_type, fields, confidence):
    flags = []
    required = ID_FIELDS if document_type == "id_card" else LEASE_FIELDS
    for key in required:
        if not fields.get(key):
            flags.append({"field": key, "code": "missing"})
        elif confidence.get(key, 0) < 0.65:
            flags.append({"field": key, "code": "low_confidence"})

    if document_type == "rental_agreement":
        keys = ("lease_start", "lease_end")
        parser = lease_date
    else:
        keys = ("date_of_birth", "date_of_issue", "expiry_date")
        parser = id_date
        id_number = fields.get("id_number")
        if id_number and not re.fullmatch(r"[A-Z][A-Z0-9]{7,10}", id_number):
            flags.append({"field": "id_number", "code": "invalid_format"})

    dates = []
    for key in keys:
        value = fields.get(key)
        parsed = parser(value) if value else None
        if parsed is None and value:
            flags.append({"field": key, "code": "invalid_date"})
        if parsed is not None:
            dates.append((key, parsed))

    for (_, earlier), (key, later) in zip(dates, dates[1:]):
        if later < earlier:
            flags.append({"field": key, "code": "invalid_date_order"})
    return flags
