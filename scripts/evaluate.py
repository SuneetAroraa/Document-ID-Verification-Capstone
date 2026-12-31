"""Score five document cases. The private ID truth JSON stays outside the repo."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import time
from urllib.request import Request, urlopen
from uuid import uuid4

from fixtures import LEASE_FIELDS, fixtures


def call(base, endpoint, body=None, headers=None):
    request = Request(base + endpoint, data=body, headers=headers or {})
    with urlopen(request, timeout=180) as response:
        return json.load(response)


def upload(base, path):
    boundary = f"verify-{uuid4().hex}"
    prefix = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="input"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode()
    body = prefix + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    return call(base, "/api/jobs", body, {"Content-Type": f"multipart/form-data; boundary={boundary}"})


def normalize(value):
    return re.sub(r"\W+", "", (value or "").casefold())


def score_case(base, label, path, kind, expected, expected_flags):
    job = upload(base, path)
    endpoint = f"/api/jobs/{job['id']}"
    deadline = time.monotonic() + 360
    while time.monotonic() < deadline:
        job = call(base, endpoint)
        if job["status"] not in {"queued", "processing"}:
            break
        time.sleep(0.4)
    else:
        raise TimeoutError(f"{label} did not finish")

    audit = call(base, endpoint + "/audit")
    stages = list(dict.fromkeys(event["stage"] for event in audit))
    if job["status"] == "failed":
        observed_flags = {"unsupported"} if "Supported documents" in (job["error"] or "") else {"processing_failure"}
        fields = {}
    else:
        fields = job["result"]["fields"]
        observed_flags = {f'{flag["field"]}:{flag["code"]}' for flag in job["result"]["flags"]}
        decision = "reject" if observed_flags else "approve"
        if job["finalized_at"] is not None:
            raise AssertionError("Finalized before the reviewer decision")
        job = call(base, endpoint + "/decision", json.dumps({"decision": decision}).encode(),
                   {"Content-Type": "application/json"})
        if bool(job["finalized_at"]) != (decision == "approve"):
            raise AssertionError("Reviewer decision did not control finalization")
    matched_fields = [key for key, value in expected.items()
                      if normalize(value) == normalize(fields.get(key))]
    mismatched_fields = sorted(set(expected) - set(matched_fields))
    return {
        "case": label, "classification": job["document_type"],
        "classification_correct": job["document_type"] == kind,
        "matches": len(matched_fields), "fields_scored": len(expected),
        "fields_missed": mismatched_fields,
        "expected_flags": sorted(expected_flags), "observed_flags": sorted(observed_flags),
        "validation_correct": observed_flags == set(expected_flags),
        "false_accept": bool(expected_flags) and not observed_flags,
        "false_reject": not expected_flags and bool(observed_flags),
        "outcome": job["status"], "stages": stages,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--id-truth", type=Path, required=True,
                        help='Private list of two objects with "path", "fields" and optional "flags"')
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    truth = json.loads(args.id_truth.read_text())
    if len(truth) != 2 or any(not sample["fields"] for sample in truth):
        parser.error("Two ID documents with independently established fields are required.")
    if Path(truth[0]["path"]).resolve() == Path(truth[1]["path"]).resolve():
        parser.error("The two ID cases must be distinct documents.")
    with TemporaryDirectory() as directory:
        valid, invalid, unsupported, _ = fixtures(Path(directory))
        cases = [
            (f"ID-{index:02}", Path(sample["path"]), "id_card", sample["fields"], sample.get("flags", []))
            for index, sample in enumerate(truth, 1)
        ]
        cases.extend([
            ("LEASE-01", valid, "rental_agreement", LEASE_FIELDS, []),
            ("LEASE-02", invalid, "rental_agreement", {**LEASE_FIELDS, "lease_end": "2026-03-31"},
             ["lease_end:invalid_date_order"]),
            ("UNSUPPORTED-01", unsupported, None, {}, ["unsupported"]),
        ])
        results = [score_case(args.base, *case) for case in cases]
    args.output.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
