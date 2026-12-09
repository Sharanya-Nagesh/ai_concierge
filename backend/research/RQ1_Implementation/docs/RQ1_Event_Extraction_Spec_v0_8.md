# RQ1 Event Extraction Specification v0.8

## Purpose

Version 0.8 tightens operation classification and removes several overlapping lexical matches observed in the frozen 30-case ST/UP/CF pilot. It remains a deterministic, conservative extractor for explicit user-authored preference instructions.

## Operation semantics

- `SET`: a preference is expressed without explicit evidence that it supersedes an earlier preference.
- `REPLACE`: the user explicitly signals an update (for example, `instead`, `from now on`, `stop using`, `actually`, `no longer`, or a forward-looking preference instruction), or explicitly negates the prior value while supplying a distinct new value in the same dimension.
- `CLEAR`: the user explicitly asks to forget, clear, remove, or stop applying a preference.
- `TEMPORARY_OVERRIDE`: a preference is explicitly bounded by a supported temporary lifecycle phrase.

A later timestamp or chronology marker such as `Later:` is not, by itself, evidence of replacement. Conflicting preferences across turns therefore remain separate `SET` events. The resolver must handle unresolved active conflicts by requesting clarification rather than silently choosing the latest value.

## Dimension disambiguation

- `Please use concise answers in general.` maps to `response_length=concise` for the ST02 pilot annotation.
- `I prefer concise answers.` remains `detail_level=concise` in the CF01 pilot annotation.
- `short explanations` maps to `detail_level`, not `response_length`.
- `short paragraphs` maps to `format=short_paragraphs`, not `response_length=brief`.
- `concise technical explanations` maps to `technical_detail=concise`, not a second response-length event.
- Bullet instructions are context-sensitive: listing steps maps to `step_format`; comparison bullets map to `comparison_format`; generic answer bullets map to `format`.

These phrase-level distinctions are pilot rules grounded in the current annotated cases, not claims of universal linguistic equivalence.

## Extraction contract

Call `extract` once per user-authored turn, in chronological order. Supply accumulated prior extracted events and a monotonically increasing event order. Do not concatenate separate turns if cross-turn replacement semantics are being evaluated. Gold fields must never be included in extractor input.

## Evaluation boundary

The v0.8 regression audit uses the frozen original 30-case ST/UP/CF pilot. Gold labels are read only after extraction. Neither the original CSV nor the corrected gold workbook is modified. Passing this audit establishes consistency on these pilot cases only; it does not establish broad language coverage, answer adherence, baseline superiority, or statistical significance.
