# RQ1 Event Extraction Specification v0.2 — Replacement Scope Inheritance

## Change from v0.1

Replacement events can inherit the scope of the preference they explicitly supersede. The extractor accepts `prior_events` as an optional argument.

## Rules

1. An explicit scope in the current instruction takes precedence.
2. For wording such as `Use Java instead of Python`, identify the prior active event with the same preference dimension and the named old value; inherit its `scope_kind` and `scope_target`.
3. For anaphoric wording such as `Change that to Java`, inherit the scope of the unique most-recent active prior event of the same dimension.
4. If a history is supplied but the antecedent is missing or ambiguous, mark the replacement scope `UNKNOWN`, mark lifecycle status `UNKNOWN`, and emit an abstention. Do not silently broaden it to GLOBAL.
5. When `prior_events` is omitted, v0.1 standalone behavior is retained for backwards compatibility.
6. Unrelated dimensions and events are never modified by extraction. The resolver remains responsible for applying REPLACE semantics to stored state.

## API

`extract(text, source_turn=None, event_order_start=1, lifecycle_context=None, prior_events=None)`

`prior_events` must contain normalized event dictionaries. Only ACTIVE, non-CLEAR events with a known scope are eligible antecedents.

## Scope of validation

The tests validate deterministic extraction and scope inheritance for the covered English patterns. They do not establish multilingual or open-domain generalization.
