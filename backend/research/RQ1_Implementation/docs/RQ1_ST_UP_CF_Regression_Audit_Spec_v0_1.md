# ST/UP/CF Regression Audit Specification v0.1

## Purpose
Create a reproducible diagnostic audit for the 30 primary pilot cases: 10 stable preference controls (ST), 10 explicit updates (UP), and 10 ambiguous conflicts (CF).

## Procedure
1. Read the frozen original pilot CSV.
2. Select rows by `test_case_id` prefix ST, UP, or CF.
3. Pass only `conversation_history` to Event Extractor v0.2.
4. After extraction, compare extracted event dimensions/values with evaluation-only gold fields.
5. Preserve extracted events and abstentions in a CSV audit output.

## Interpretation
ST/UP exact key-value matching is a narrow extraction diagnostic, not final response adherence. CF cases are marked for conflict-handling review because correct behaviour is clarification rather than selecting a gold value. A CF row must not be counted as a simple extraction pass.

## Known limitations
- Multi-sentence histories are processed as one extraction input; this does not by itself prove chronological event-state handling.
- The current extractor's vocabulary does not cover every preference dimension in the 30-case pilot.
- Replacement inheritance and operation semantics need further validation against UP cases.
- No LLM answer generation or baseline top-k comparison occurs in this audit.
- This is a hand-authored English pilot, not a representative user benchmark.
