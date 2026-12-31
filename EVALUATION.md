# Evaluation

Five documents ran through the localhost FastAPI service with the Phase 3 EasyOCR CPU reader. The supplied ID dataset views inspected showed repeated captures of the same card. This evaluation counts one supplied card as a reference and uses a separate synthetic ID for the second ID case. The reference helped verify the bilingual captions, so its result is a regression check. The other four cases are fictional.

| Case | Classification | Field matches | Expected validation | Observed validation | Outcome |
| --- | --- | ---: | --- | --- | --- |
| ID-01 | Identity card | 5/5 | None | None | Approved |
| ID-02 | Identity card | 5/5 | None | None | Approved |
| LEASE-01 | Rental agreement | 5/5 | None | None | Approved |
| LEASE-02 | Rental agreement | 5/5 | lease end (invalid date order) | lease end (invalid date order) | Rejected |
| UNSUPPORTED-01 | Unsupported | N/A | unsupported | unsupported | Failed |

**Results.** Classification 5/5. Field extraction 20/20 normalized matches. Validation 5/5 exact flag sets. False accepts 0/2 flagged or unsupported cases. False rejects 0/3 expected valid cases.

The reference fields were read from the supplied image before the scored run. Synthetic reference values come from the fixture generator. Matching folds case and removes whitespace and punctuation. Each supported document contributes five fields. The unsupported input contributes to classification and validation only.

The runner submitted an explicit review decision for each supported case. It approved cases with no observed flags and rejected flagged cases. The invalid rental agreement tests whether correct OCR can still produce a validation failure. The unsupported document was stopped at classification.

These five cases cover the supported templates and two adverse outcomes. Additional distinct ID cards and more photos under different lighting are needed to estimate performance on those inputs.

## Reproduce

With the app running, create a private JSON array with two objects. Each object contains a local `path`, an expected `fields` dictionary and an optional `flags` list. Use distinct IDs. The runner generates the three other cases and publishes only case identifiers, scores and field names.

```sh
python scripts/evaluate.py --id-truth /path/to/private-id-labels.json --output results.json
```
