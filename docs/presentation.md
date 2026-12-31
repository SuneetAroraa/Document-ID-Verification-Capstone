# Five-minute presentation and Q&A

| Time | Show | Explain |
| --- | --- | --- |
| 0:00–0:45 | Upload screen and architecture | The input can be an ID image or a one-page rental agreement. The first three phases supply image metadata, scanner cleanup and OCR. |
| 0:45–1:55 | Valid fictional rental agreement | Classify the document, scan it, read the fields, and inspect progress and confidence. |
| 1:55–2:45 | Pending review and approval | A record stays pending until the reviewer acts. Show the audit event and approved state. |
| 2:45–3:45 | Agreement with reversed dates | Explain the validation rule. Reject the flagged agreement and show the outcome. |
| 3:45–5:00 | Audit, evaluation, and Docker | Show stage-by-stage evidence and the five evaluation cases. Explain Compose startup and limitations. |

## Q&A

**Where is the original code used?**

Intake imports the Phase 1 metadata reader, Phase 2 exports the scanner helpers, and Phase 3 owns the detector, OCR and ID parsing. Fixes are made in those source modules, then the exact source is packaged for Docker.

**What prevents two decisions?**

The SQLite update matches only a pending job. The update and audit insert run in a single transaction. Later decisions return a conflict.

**How do you avoid guessing an ID field?**

The parser uses field captions and box locations. A missing or uncertain value is visible in validation. The reviewer controls finalization.

**How was quality measured?**

Compare normalized extracted fields against independently established values. For validation, compare the full set of flags and report false accepts and false rejects with denominators.

**What does the audit retain?**

Job and event IDs, stage inputs and outputs as summaries, confidence and rule outcomes, and the reviewer decision. Document values are kept in the private job record.
