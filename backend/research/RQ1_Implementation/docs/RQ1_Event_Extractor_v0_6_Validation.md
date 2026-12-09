# Event Extractor v0.6 — validation record

## Frozen pilot regression audit

The v0.6 extractor was run against the unchanged 30-case ST/UP/CF pilot audit. Each newline-separated user history entry was processed as a separate turn, with accumulated prior extracted events passed forward. Evaluation fields were accessed only by the audit harness after extraction.

| Family | Cases | Diagnostic result |
|---|---:|---:|
| ST | 10 | 10/10 expected key/value found |
| UP | 10 | 10/10 expected key/value found with final target event marked REPLACE |
| CF | 10 | 10/10 competing values preserved under the evaluation dimension |

Total extracted events: 63.

These are **pilot-set diagnostic results only**. They are not general-language precision/recall, do not establish correctness outside the frozen 30 cases, and do not prove that the downstream resolver handles conflicts correctly. CF cases intentionally preserve competing evidence; the resolver must still apply the specified clarification/conflict policy.

## Focused tests

Six v0.6 unit tests passed, covering the four prior UP failures, CF01 dimension consistency, and a guard that keeps the existing concise response-length behavior.

## Known limitation

The extractor remains deterministic and rule-based. It may abstain on paraphrases, code-mixed wording, implicit preferences, and unsupported dimensions. Do not describe it as universally accurate or production-ready based on this pilot alone.
