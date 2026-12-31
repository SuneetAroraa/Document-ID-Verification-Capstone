import re
import unicodedata
from typing import Optional
from pydantic import BaseModel, Field
if __package__:
    from .trace_logging import log
else:
    from trace_logging import log
from datetime import datetime

class OCR_Output(BaseModel):
    name: Optional[str] = None
    id_number: Optional[str] = None
    date_of_birth: Optional[str] = None
    date_of_issue: Optional[str] = None
    expiry_date: Optional[str] = None
    confidence_scores: dict[str, float] = Field(default_factory=dict)
    raw_text: str = ""

def parse_date_str(text):
    try:
        return datetime.strptime(text, "%d-%m-%Y")
    except ValueError:
        return None

DATE_PATTERN = re.compile(r"(?<!\d)(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4})(?!\d)")
ID_PATTERN = re.compile(r"\b[A-Z][A-Z0-9]{7,10}\b")
LABELS = {
    "given_name": r"given\s*names?|first\s*name|emri",
    "surname": r"sur\s*name|last\s*name|mbiemri",
    "date_of_birth": r"date\s+of\s+birth|birth\s*date|datelindja|data\s+e\s+lindjes",
    "date_of_issue": r"date\s+of\s+issue|issue\s*date|data\s+e\s+leshimit",
    "expiry_date": r"(?:date\s+of\s+)?expir[yea](?:tion|y)?(?:\s+date)?|valid\s+until|data\s+e\s+skadimit",
    "id_number": r"personal\s*(?:no|number)|document\s*(?:no|number)|id\s*(?:no|number)|nr\.?\s*personal|numri\s+personal",
}
# OCR can join bilingual captions and read the printed slash as a lowercase "l".
LABELS = {
    key: re.compile(rf"(?:\b|(?<=[l/]))(?:{value})\b", re.I)
    for key, value in LABELS.items()
}


def plain(text):
    return "".join(
        char for char in unicodedata.normalize("NFKD", text.lower())
        if not unicodedata.combining(char)
    )


def extract_date_from_row(text):
    match = DATE_PATTERN.search(text)
    if match is None:
        return None
    day, month, year = match.groups()
    return f"{int(day):02d}-{int(month):02d}-{year}"


def group_into_rows(results, y_tolerance=15):
    items = sorted(results, key=lambda r: r[0][0][1])

    if not items:
        return []

    rows = []
    current_row = [items[0]]
    current_y = items[0][0][0][1]

    for item in items[1:]:
        y = item[0][0][1]
        if abs(y - current_y) <= y_tolerance:
            current_row.append(item)
            current_y = y
        else:
            rows.append(current_row)
            current_row = [item]
            current_y = y
    rows.append(current_row)

    merged = []
    for row in rows:
        row.sort(key=lambda item: item[0][0][0])
        merged_text = " ".join(t for (_, t, _) in row)
        row_conf = min(float(c) for (_, _, c) in row)
        top_y = row[0][0][0][1]
        merged.append(([[0, top_y]], merged_text, row_conf))
    return merged


def field_value(field, text):
    text = text.strip(" /:.;")
    if not text or any(label.search(plain(text)) for label in LABELS.values()):
        return None
    if field.startswith("date_") or field == "expiry_date":
        return extract_date_from_row(text)
    if field == "id_number":
        match = ID_PATTERN.search(text.upper())
        return match.group() if match and any(c.isdigit() for c in match.group()) else None
    if re.fullmatch(r"[^\W\d_]+(?:[ '\u2019-][^\W\d_]+)*", text):
        return text
    return None


def bounds(box):
    return min(point[0] for point in box), min(point[1] for point in box)


def extract(results, image_height, trace_path="trace.jsonl"):
    values = {}
    scores = {}
    ordered = [(bounds(box), text.strip(), float(score))
               for box, text, score in results if score >= 0.4]
    for (x, y), text, score in ordered:
        normalized = plain(text)
        for field, label in LABELS.items():
            match = label.search(normalized)
            if match is None:
                continue
            # Combined bilingual captions may contain a second label.
            end = max(found.end() for found in label.finditer(normalized))
            inline = field_value(field, text[end:])
            if inline:
                candidates = [(0, inline, score)]
            else:
                candidates = []
                for (other_x, other_y), other, other_score in ordered:
                    dx, dy = other_x - x, other_y - y
                    below = 0 < dy <= image_height * 0.10 and abs(dx) <= image_height * 0.14
                    alongside = abs(dy) <= image_height * 0.018 and dx > 0
                    if (below or alongside) and (value := field_value(field, other)):
                        candidates.append((abs(dy) + abs(dx) * 0.12,
                                           value, other_score))
            if candidates:
                _, value, confidence = min(candidates, key=lambda item: item[0])
                if confidence > scores.get(field, 0):
                    values[field], scores[field] = value, confidence

    # A well-formed standalone identifier is useful on cropped cards where its caption is absent.
    if "id_number" not in values:
        candidates = [(text.upper(), score) for _, text, score in ordered
                      if ID_PATTERN.fullmatch(text.upper()) and any(c.isdigit() for c in text)]
        if len(candidates) == 1:
            values["id_number"], scores["id_number"] = candidates[0]

    names = [values.pop(key, None) for key in ("given_name", "surname")]
    name_scores = [scores.pop(key) for key in ("given_name", "surname") if key in scores]
    if all(names):
        values["name"] = " ".join(names)
        scores["name"] = min(name_scores)

    log(trace_path, "parse", {"fields_found": sorted(values), "confidence_scores": scores})
    raw_text = " ".join(row[1] for row in group_into_rows(results))
    return OCR_Output(**values, confidence_scores=scores, raw_text=raw_text)
