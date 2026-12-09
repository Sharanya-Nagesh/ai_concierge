# ST/UP/CF Extraction Audit Results v0.1

- Frozen cases inspected: 30 (ST=10, UP=10, CF=10)
- Diagnostic exact key/value found: 3
- ST/UP cases missing or mismatching expected key/value: 17
- CF cases requiring separate conflict-handling review: 10
- Audit harness unit tests: 1/1 passed

These counts are **diagnostic coverage findings**, not an overall controller pass rate. CF is intentionally not scored as a value match: the expected behaviour is clarification. The current extractor does not yet cover enough preference dimensions and phrase variants to pass the ST/UP key-value audit. Do not proceed to baseline/proposed paired model runs on the strength of the earlier TM/SC acceptance result alone.

The detailed per-case evidence is in `st_up_cf_audit.csv`. Gold values are included only in the evaluation output; the extractor receives conversation history only. The original dataset is read-only.

## Recommended remediation order
1. Expand dimension/value extraction for uncovered stable preference types (examples, step format, complexity, explanation order, units, addressing, solution style, domain examples).
2. Implement explicit cross-turn update operation handling, including chronology and superseded event linkage.
3. Add conflict-state detection for CF cases; require clarification and avoid mutating permanent state.
4. Re-run the same frozen 30-case audit. Any rule changes should be versioned as a new extractor release and recorded before evaluation.
