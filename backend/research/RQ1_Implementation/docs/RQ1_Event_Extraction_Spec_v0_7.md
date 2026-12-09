# RQ1 Event Extraction Specification v0.7

## Purpose
A deterministic, conservative, evidence-backed preference event extractor for one user-authored turn. Extraction identifies candidate preference events; it does not resolve competing preferences or infer unstated intent.

## Changes from v0.6
- `concise answers` and `detailed answers` map to `detail_level`, not duplicate `response_length` events.
- The matched evidence span for those phrases is the adjective (`concise` / `detailed`), not the full noun phrase.
- `concise and detailed answers` (and the reverse order) is treated as a same-dimension ambiguity and abstains.
- `I don't want examples` is recognized as `include_example=no`.
- `detailed technical explanations` maps only to `technical_detail=detailed`; incidental `detail_level` and `explanation_style` events are suppressed.
- Standalone `detailed explanations` remains `detail_level=detailed`.
- Existing lifecycle, scope inheritance, and cross-turn replacement behavior are retained.

## Dimension precedence
The phrase-specific rules take precedence over generic lexical matches. In particular:
- `concise answers` -> `detail_level=concise`
- `concise` (without the `answers` construction) -> `response_length=concise`
- `detailed explanations` -> `detail_level=detailed`
- `detailed technical explanations` -> `technical_detail=detailed`

## Caller contract
Call `extract()` once per user-authored turn. Supply monotonically increasing `source_turn` and `event_order_start`, and pass accumulated prior extracted events as `prior_events`. Never include assistant text, gold annotations, or evaluation labels in extractor input.

## Conflict policy
- Competing values for one dimension within a single turn abstain with `multiple_values_same_dimension`.
- A later separate turn changing an active same-dimension value may be marked `REPLACE`.
- Event extraction does not itself prove the replacement is semantically correct; downstream resolution and audits remain separate.

## Validation
The full local unittest suite is the implementation regression gate. The frozen ST/UP/CF pilot audit remains a separate diagnostic and must not be represented as a general-language accuracy guarantee.
