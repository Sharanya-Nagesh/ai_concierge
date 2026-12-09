# RQ1 Event Extraction Specification v0.6

## Purpose
A conservative, deterministic extractor for explicit preference instructions in one user-authored turn. It emits evidence-backed candidate events; it does not decide final preference state or resolve genuine conflicts.

## v0.6 changes
- Extracts explicit first-name addressing requests so later disallow-name instructions can be represented as replacements.
- Recognizes “give hints before revealing solutions” as `solution_style=hints_first`.
- Retains “precise technical explanations” as `explanation_style=precise_technical`; technical wording is no longer discarded by an over-broad cleanup rule.
- Recognizes numeric word limits (for example, “under 100 words”) as explicit `response_length` values such as `under_100_words`, allowing later full-explanation instructions to replace them.
- Adds contextual `detail_level=concise` and `detail_level=detailed` candidates for phrases “concise answers” and “detailed answers”, while retaining generic `response_length=concise` for other concise instructions.

## Caller contract
Call `extract()` once per user-authored turn. Supply monotonically increasing `source_turn` and `event_order_start`, and pass the accumulated prior extracted events as `prior_events`. Do not concatenate separate turns. Do not pass evaluation labels or gold annotations to the extractor.

## Safety and interpretation
- Only explicit preference cues plus matched preference values produce events.
- Unsupported or ambiguous wording may abstain.
- Cross-turn value changes may be labelled `REPLACE` when the same dimension has a different active prior value. This is an event annotation, not proof that a conflict is resolved.
- Multiple competing values in a single turn must remain visible or abstain; the downstream resolver owns conflict policy.
- Gold/evaluation fields are for the audit harness only and must never be included in extractor input.

## Validation
The frozen 30-case ST/UP/CF audit is diagnostic. v0.6 target results are recorded in `outputs/RQ1_ST_UP_CF_Regression_v0_6_Audit.csv`. These metrics do not establish general-language accuracy or end-to-end controller performance.
