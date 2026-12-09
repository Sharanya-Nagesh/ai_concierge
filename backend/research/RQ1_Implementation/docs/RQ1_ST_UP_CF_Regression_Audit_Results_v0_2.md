# RQ1 ST/UP/CF Extraction Audit Results v0.2

## Scope and method

- Frozen cases: 30 (ST=10, UP=10, CF=10).
- Extractor under test: Event Extractor v0.5.
- Input: `conversation_history` only. Evaluation fields (`preference_key`, `expected_active_value`, and related gold fields) are read only after extraction.
- Each non-empty newline-separated history entry is treated as a separate user turn. A leading `User:` or `Later:` label is stripped as transcript formatting, not passed as preference content.
- Extracted events are accumulated and passed as `prior_events` to the next turn.
- Original dataset is read-only.

## Results

| Family | Cases | Result |
|---|---:|---:|
| ST | 10 | 10/10 expected key/value found |
| UP | 10 | 6/10 expected key/value found with final target event marked `REPLACE`; 3/10 target found but final event not `REPLACE`; 1/10 target missing |
| CF | 10 | 9/10 cases preserved both competing values under the evaluation dimension; 1/10 failed this diagnostic |

Total extracted events: 54.

These are diagnostic extraction metrics, not an end-to-end controller pass rate. For CF, preserving both values in an event log does not itself prove that the resolver asks for clarification or avoids mutating active preference state.

## Case-level findings

- UP04, UP05, and UP08: expected target values were found, but the final target event remained `SET`, because the earlier preference was not extracted into the same dimension.
- UP06: target preference was not extracted; the first turn produced an `explanation_style=analogies` event, while the later technical-language instruction did not produce the expected target dimension/value.
- CF01: competing wording was split across `response_length` and `detail_level`, rather than represented as two values under one evaluation dimension.
- CF05: positive `table` and later `no_table` values were both retained; the latter was classified as `REPLACE`. The audit checks preservation, not the correctness of the downstream conflict policy.

## Interpretation and next work

1. Repair phrase coverage for addressing preference, solution disclosure, word-limit removal, and simple-analogy-to-technical-language updates.
2. Resolve ontology boundaries for concise/detailed wording so semantically competing instructions map consistently where the gold specification expects one dimension.
3. Keep extraction evidence separate from lifecycle/resolver decisions. A `REPLACE` event in the log must not silently settle an unresolved conflict if the CF policy requires clarification.
4. Add focused tests for the four UP gaps and CF01 before changing the extractor version.

## Reproducibility

Run from the project root with the v0.5 extractor installed at `src/rq1_controller/event_extractor.py`:

```powershell
$env:PYTHONPATH = "$PWD/src"
python scripts/run_v05_st_up_cf_audit.py --dataset data/original/Preference_Memory_Refined_Pilot_Dataset.csv --output outputs/regression/RQ1_ST_UP_CF_Regression_v0_2_Audit.csv
```

The script is a diagnostic harness. Its newline-as-turn segmentation is suitable for this frozen pilot transcript format; it is not a general-purpose conversation parser.
