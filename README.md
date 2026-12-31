# Document & ID Verification Capstone

A local verification service for image uploads. Upload an identity card or a one-page rental agreement, watch the pipeline progress, inspect the extracted fields, and explicitly approve or reject the record. Approval is the only action that sets the finalization timestamp.

## Run with Docker Compose

```sh
docker compose up --build
```

Open [the local app](http://127.0.0.1:8000). The first build downloads the pinned Python dependencies and EasyOCR’s English model files. The service binds to loopback by default. SQLite jobs and audit events persist in a Docker volume.

For a quick trial, generate fictional samples with the following command from the capstone directory. Upload `rental-valid.png`, then compare it with `rental-invalid.png`.

```sh
python scripts/fixtures.py /tmp/verification-fixtures
```

Accepts a single JPEG, PNG or TIFF, up to 12 MB and 18 million pixels.

## Architecture

```mermaid
flowchart LR
    Browser["Upload and review UI"] --> Intake["Phase 1 · image metadata"]
    Intake --> Type["Capstone · classify document"]
    Type --> Clean["Phase 2 · flatten and deskew"]
    Clean --> OCR["Phase 3 · crop, OCR and ID parsing"]
    OCR --> Validate["Capstone · template validation"]
    Validate --> Pending["Pending reviewer decision"]
    Pending -->|Approve| Final["Finalized record"]
    Pending -->|Reject| Closed["Rejected"]
    Intake & Type & Clean & OCR & Validate & Pending & Final & Closed --> Audit[("Append-only SQLite audit")]
    Audit -->|Server-sent events| Browser
```

| Stage | What happens |
| --- | --- |
| Intake | The Phase 1 catalogue module reads image metadata. The capstone checks format, dimensions and page count. |
| Classification | Text and labels identify the ID or rental template. An unsupported image produces a clear outcome. |
| Preprocessing | The Phase 2 scanner flattens, deskews and cleans the page. A full-frame scan covers an already-cropped image without a detectable boundary. |
| Extraction | The Phase 3 detector accepts the verified scanner crop. The Phase 3 OCR reader supplies text boxes to the original ID parser or the capstone rental parser. The extractor compares parsed results from the cleaned crop and original view. |
| Validation | The backend flags missing values, low confidence, invalid formats and date-order errors. |
| Review | SQLite stores the pending result. An approval or rejection updates the job and appends the decision in one transaction. A later decision gets HTTP 409. |
| Audit | Every event has a job ID, order, timestamp, stage and outcome. The browser can replay past events and resume an interrupted stream. |

## Reuse and development

The capstone imports `catalogue_phase`, `scanner_phase` and `extractor_phase`. Thin wrappers expose the original image operations. The modules are packaged under distinct names so their overlapping `main.py` and `app.py` files resolve correctly.

From the original workspace, use the ID project’s Python environment with EasyOCR’s model files already installed.

```sh
../venv/bin/python scripts/use_local_phases.py
PYTHONPATH=scripts ../venv/bin/python -m unittest discover -s tests -v
```

This launcher imports the original worktrees. Apply fixes there first. Then regenerate the deployment source snapshots with `../venv/bin/python scripts/snapshot_phases.py`. The snapshot manifest records each upstream base commit and exact source file hashes, including local fixes. Docker installs those packages from the checkout. Dataset images, original OCR traces and credentials are outside the build context.

## Evaluation and presentation

- [Evaluation report](EVALUATION.md)
- [Five-minute demo](docs/demo.mp4)
- [Presentation and Q&A notes](docs/presentation.md)

## Limitations

- The ID workflow targets the layout found in the supplied dataset. The rental workflow targets the labeled one-page specimen. Layout changes, glare and blur can reduce extraction accuracy.
- Verification checks what was read from the document against template rules. A reviewer uses the results to make a decision about the submitted record.
- The local app is for one trusted reviewer. It has no identity or access-management integration. Keep the default local binding for the demo.
- The audit log enforces append-only writes through SQLite triggers. Anyone with direct administrative control of the database file can replace it.
- Pending jobs survive an application restart. In-flight jobs interrupted by a restart report failure and can be uploaded again. Preview images are cleared after the reviewer’s decision. Extracted fields stay in the private database.
