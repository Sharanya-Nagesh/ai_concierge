# Event Extraction Specification v0.5

## Scope
This is an incremental deterministic lexical extractor update. It does not change the dataset, gold annotations, resolver, or lifecycle manager.

## Changes
- Removes duplicate events caused by overlapping lexical rules when dimension, value, and evidence span are identical.
- Maps `when listing steps` bullet instructions to `step_format`, not `comparison_format`.
- Maps `intuition first` to `explanation_order` without also emitting a conceptual `explanation_style`.
- Avoids mapping `technical explanations` to an unrelated explanation-style dimension.
- When a new user turn is extracted separately and `prior_events` are supplied, a changed value for an existing dimension is marked `REPLACE`.
- Multiple competing values found in the same submitted turn remain `SET` events so the resolver can detect conflicts.
- Preserves positive and negative table preferences in a conflict case rather than deleting the positive event.

## Caller contract
Call `extract()` once per user-authored turn, passing the previous active events as `prior_events` and an increasing `source_turn`. Do not concatenate separate user turns into one extraction call if cross-turn replacement semantics are required.

## Limitations
The extractor remains lexical and pilot-ontology-specific. It does not establish multilingual generalization or robust paraphrase coverage. Scope inheritance and lifecycle semantics remain subject to resolver and lifecycle tests.
