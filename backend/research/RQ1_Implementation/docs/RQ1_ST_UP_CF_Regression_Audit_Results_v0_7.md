# RQ1 ST/UP/CF Regression Audit — Event Extractor v0.7

## Purpose and evaluation boundary
This is a chronological diagnostic audit of the frozen 30-case ST/UP/CF pilot. The original conversation history is the only input to the extractor. Gold fields (`preference_key` and `expected_active_value`) are read only after extraction for evaluation. The original CSV and corrected gold workbook are not modified.

## Execution
- Extractor: `rq1-event-extractor-v0.7` from the v0.7 incremental implementation.
- Dataset: `data/original/Preference_Memory_Refined_Pilot_Dataset.csv`.
- Turn handling: each non-empty line of `conversation_history` is passed separately, in order; accumulated prior extracted events are supplied for cross-turn handling.
- Audit output: `outputs/regression/RQ1_ST_UP_CF_Regression_v0_7_Audit.csv`.

## Results

| Family | Cases | Diagnostic passes | Findings |
|---|---:|---:|---|
| ST — stable preferences | 10 | 9 | ST02 maps “concise answers” to `detail_level`; gold expects `response_length`. |
| UP — explicit updates | 10 | 10 | Target values are found and latest same-dimension events are marked `REPLACE`. |
| CF — ambiguous conflicts | 10 | 0 | Both values are extracted, but the later event is marked `REPLACE`; all ten cases require preserving competing values as `SET` and leaving the preference ambiguous. |
| **Total** | **30** | **19** | **11 semantic failures** |

The 19/30 figure is a strict diagnostic pass count: ST requires exact dimension/value mapping, UP requires target value plus `REPLACE`, and CF requires at least two distinct values on the expected dimension with every competing event marked `SET`.

## Key interpretation
1. v0.7's implicit cross-turn replacement inference is too aggressive. A later turn alone is not sufficient evidence that a prior preference was superseded.
2. Explicit replacement language should produce `REPLACE`; unqualified conflicting preferences should remain competing `SET` events and be surfaced to the resolver as ambiguous.
3. ST02 indicates an unresolved dimension ontology boundary between response brevity and detail level. Do not patch this solely to satisfy one case; check the frozen dimension definitions and other examples before changing the mapping.
4. CF event value recall is not the same as conflict correctness. All ten CF cases retain two values, but operation semantics are wrong, so they are not counted as passes.

## Limitations
- This is a small, hand-authored English pilot, not a representative language benchmark.
- It measures extraction diagnostics only. It does not evaluate final answer adherence, the baseline top-k system, LLM response quality, or statistical significance.
- It does not establish general-language accuracy.

## Decision
Do not freeze v0.7 as the final event-extraction baseline and do not start the 70-case paired experiment yet. The next targeted change should make `REPLACE` depend on explicit replacement evidence (or an independently specified unambiguous update cue), while preserving ambiguous cross-turn values as `SET`. Resolve the ST02 dimension mapping against the frozen ontology before modifying it.
