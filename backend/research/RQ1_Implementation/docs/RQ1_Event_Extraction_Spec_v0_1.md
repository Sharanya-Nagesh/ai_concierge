# RQ1 Event Extraction Specification v0.1

## Purpose

Extract explicit preference events from a single user-authored utterance before lifecycle processing and scope resolution. The module is deterministic and rule-based; it does not call an LLM, infer preferences from assistant text, or read evaluation gold labels.

## Input and output

`PreferenceEventExtractor.extract(text, source_turn=None, event_order_start=1, lifecycle_context=None)` returns a dictionary containing `events`, `abstentions`, counts and `ruleset_version`.

Each event includes `event_id`, `dimension`, `value`, `operation`, `scope_kind`, `scope_target`, `expires_after`, `lifecycle_id`, `lifecycle_status`, `event_order`, `source_turn`, `source_evidence`, offsets, and extraction `rule_id`.

## Supported extraction

The v0.1 lexicon covers explicit values for response length, programming language, response language, tone, comparison format, output format, language complexity, explanation style, unit preference, and selected inclusion dimensions (examples, limitations, complexity, transliteration).

Preference cues are required. Examples include `I prefer`, `I want`, `use`, `always use`, `answer in`, `please use`, and explicit negation for supported inclusion dimensions. A value word without a preference cue is not accepted as an event.

## Scope and lifecycle

- No explicit scope marker: `GLOBAL`.
- Recognized topic marker: `TOPIC` with an exact canonical target.
- Recognized temporary marker: lifecycle scope such as `TASK`, `ANSWER`, `SESSION`, `TODAY`, `DRAFT`, `COMPARISON`, or `NEXT_QUESTION`.
- Temporary markers require a matching lifecycle identifier from the caller. If absent, the event is emitted with `lifecycle_status=UNKNOWN`; lifecycle policy must abstain rather than guess an expiry.
- Multiple topic scopes in one utterance are marked `UNKNOWN` rather than guessed.

## Operations

- `SET`: explicit new preference.
- `REPLACE`: explicit replacement phrasing; the replacement value is selected from the new-value side of the phrase.
- `CLEAR`: explicit forget/clear/remove instruction associated with a supported dimension.
- `TEMPORARY_OVERRIDE`: explicit preference with a recognized temporary scope.

## Abstention rules

The extractor abstains when a value appears without a preference cue, when multiple distinct values for one dimension occur in the same sentence without a clear replacement relation, or when a value/dimension is outside the v0.1 lexicon. It does not infer complex preferences such as solution strategy from vague statements.

## Limitations

This is a narrow English lexical pilot. It is not multilingual, not a general semantic parser, and has not been evaluated on the full 70-case paired dataset. Its test suite checks deterministic rule behaviour, not production extraction accuracy. Expand the lexicon only under a new version and freeze it before the primary paired experiment.
