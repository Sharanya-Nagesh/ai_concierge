# RQ1 Trace Logger Specification v0.1

## Purpose

Provide append-only, structured observability for the RQ1 event-to-resolution pipeline. The logger is a separate component and does not change extraction, lifecycle, classification, or resolution decisions.

## Inputs

- `log_ingestion(user_text, source_turn, extraction)`: records extracted events and abstentions.
- `log_boundary(boundary, result)`: records lifecycle transitions or an explicit no-match outcome.
- `log_resolution(query, source_turn, output)`: records classifier status/targets and resolver trace decisions.

## Privacy behaviour

Raw user text is excluded by default. A SHA-256 fingerprint is recorded for correlation. `include_query_text=True` explicitly enables raw query logging and should only be used with synthetic or approved research data. Evidence spans/phrases emitted by the extractor are retained as event evidence; review them before storing real participant data.

## Outputs

- In-memory ordered records with `run_id` and monotonically increasing `sequence`.
- JSON Lines export for lossless structured trace storage.
- CSV export for spreadsheet-based error analysis.

## Trace stages

- `extraction`: `event_extracted`, `abstained`, or `no_event`.
- `lifecycle`: `status_transition` or `no_matching_transition`.
- `classification`: classifier outcome.
- `resolution`: resolver trace decisions such as `resolved`, `excluded_non_active`, `scope_not_applicable`, `clarification_required`, and `current_query_override`.

## Non-goals and limitations

- Does not infer missing decisions or alter controller state.
- Does not provide tamper-proof audit storage, encryption, access control, or retention management.
- Does not log assistant output text.
- Does not independently establish end-to-end accuracy. The trace is diagnostic evidence, not a performance metric.

## Integration example

```python
from rq1_controller.trace_logger import RQ1TraceLogger

trace = RQ1TraceLogger(run_id="pilot-001")
extraction = controller.ingest_user_turn("I prefer concise answers.", source_turn=1)
trace.log_ingestion("I prefer concise answers.", source_turn=1, extraction=extraction)

resolved = controller.resolve("Explain photosynthesis.")
trace.log_resolution("Explain photosynthesis.", source_turn=2, output=resolved)

trace.write_jsonl("outputs/traces/pilot-001.jsonl")
trace.write_csv("outputs/traces/pilot-001.csv")
```

For lifecycle boundaries, pass the return value from `controller.apply_boundary(...)` to `log_boundary`.
