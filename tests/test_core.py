from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

if find_spec("catalogue_phase") is None:
    import use_local_phases  # Use the original project files in the internship workspace.
from catalogue_phase.image_catalogue import read_image_metadata
from extractor_phase.detection import detect_and_crop
from extractor_phase.ocr import ocr
from extractor_phase.parse import extract
from scanner_phase.app import scan_image
from verification.store import StateConflict, Store
from verification.templates import validate


def box(text, y, score=0.95):
    return ([[10, y], [210, y], [210, y + 18], [10, y + 18]], text, score)


class OriginalPhaseTests(unittest.TestCase):
    def test_grayscale_tiff_metadata(self):
        with BytesIO() as buffer:
            Image.new("L", (120, 100), 64).save(buffer, "TIFF")
            self.assertEqual(read_image_metadata(buffer.getvalue()), {
                "format": "TIFF", "width": 120, "height": 100, "average_colour": "#404040",
            })

    def test_scan_missing_boundary_and_invalid_image(self):
        self.assertIsNone(scan_image(None))
        self.assertIsNone(scan_image(np.zeros((100, 150), dtype=np.uint8)))

    def test_detect_returns_prepared_image_without_writing_a_file(self):
        image = np.zeros((100, 150), dtype=np.uint8)
        self.assertIs(detect_and_crop(None, image, trace_path=None, prepared=True), image)

    def test_empty_and_low_confidence_ocr(self):
        class Reader:
            def readtext(self, *_args, **_kwargs):
                return [box("Date of birth: 12-04-1998", 30, 0.12)]
        fields = ocr(np.zeros((200, 300), dtype=np.uint8), Reader(), trace_path=None)
        self.assertIsNone(fields.date_of_birth)
        self.assertEqual(fields.raw_text, "")

    def test_partial_dates_follow_labels(self):
        fields = extract([box("Date of issue: 05-06-2024", 20),
                          box("Date of expiry: 04-06-2034", 60)], 200, None)
        self.assertIsNone(fields.date_of_birth)
        self.assertEqual(fields.date_of_issue, "05-06-2024")
        self.assertEqual(fields.expiry_date, "04-06-2034")

    def test_ocr_joined_bilingual_labels(self):
        fields = extract([
            box("mbiemrilsurname", 20), box("Reed", 33),
            box("emrilgiven name", 62), box("Avery", 77),
            box("datelindialdate of birth", 105), box("12-04-1998", 125),
        ], 200, None)
        self.assertEqual(fields.name, "Avery Reed")
        self.assertEqual(fields.date_of_birth, "12-04-1998")


class ReviewTests(unittest.TestCase):
    def test_approve_or_reject_once_and_audit_is_append_only(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "jobs.db"
            store = Store(path)
            store.initialize()
            job = store.create(100)
            store.start(job)
            store.pending(job, "id_card", {}, None)
            restarted = Store(path)
            restarted.initialize()
            self.assertEqual(restarted.job(job)["status"], "pending_review")
            self.assertIsNone(restarted.job(job)["finalized_at"])

            def decide(decision):
                try:
                    return restarted.decide(job, decision)["status"]
                except StateConflict:
                    return "conflict"

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(decide, ("approve", "reject")))
            self.assertEqual(results.count("conflict"), 1)
            final = restarted.job(job)
            self.assertEqual(bool(final["finalized_at"]), final["status"] == "approved")
            full_audit = restarted.events(job)
            self.assertEqual(restarted.events(job, full_audit[0]["sequence"]), full_audit[1:])
            for operation in ("UPDATE audit SET action='changed'", "DELETE FROM audit"):
                with self.assertRaises(sqlite3.IntegrityError), restarted.connect() as db:
                    db.execute(operation)

    def test_lease_date_order(self):
        fields = {"landlord": "A", "tenant": "B", "property_address": "C",
                  "lease_start": "2027-01-01", "lease_end": "2026-01-01"}
        self.assertEqual(validate("rental_agreement", fields, dict.fromkeys(fields, .95)),
                         [{"field": "lease_end", "code": "invalid_date_order"}])


if __name__ == "__main__":
    unittest.main()
