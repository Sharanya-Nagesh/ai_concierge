# RQ1 Scope Classifier Dataset Audit — v0.2 candidate

## Scope
- Formal contract: `RQ1_Controller_Formal_Specification_v0_2.docx`
- Ontology and corrected evaluation overlay: `RQ1_Implementation_Readiness_and_Corrected_Gold_v0_2.xlsx`
- Classifier ruleset: `rq1-scope-lexicon-v0.2`
- Audit set: 20 scope-specific cases (SC01_A–SC10_A and SC01_OUT–SC10_OUT)

## Results
- Dataset acceptance: **20/20** expected target/status outputs matched.
- Positive specialized cases: 10/10 expected target sets matched.
- Outside-scope cases: 10/10 expected fallback/other target sets matched.
- Scope-classifier unit suite: **12 tests passed** (includes the 20-case acceptance matrix).

## Important resolver contract
1. `MATCHED` may return multiple targets when they are compatible or related by a declared parent-child relationship.
2. For `frontend` + `coding`, select the more specific `frontend` preference for the same dimension.
3. For `database` + `general_programming`, select the more specific `database` preference for the same dimension.
4. `OTHER` for SC01_OUT must route to the ontology-defined `general` fallback. It must not apply the NLP-specific preference.
5. `explicit_prose` is a current-query constraint and must override conflicting step-by-step format memory for SC10_OUT.
6. `UNKNOWN` and `AMBIGUOUS` must abstain from applying scoped preferences unless a separately specified safe fallback applies.

## Provenance and integrity
- Original CSV SHA-256: `c7b8cfe7bc3f0f26b33edc3e1e3a4da92dc89b847efeccb40a4c7eabaeb74796`
- Original CSV rows/columns: 70 × 26.
- The source CSV was read only; no source rows or labels were edited.
- Corrected labels remain in the separate evaluator overlay. No expected labels or gold fields are imported by the runtime classifier.

## Interpretation limitation
This is conformance against the finite, hand-authored pilot ontology and its 20 paired cases. It is **not** an independent generalization test and does not establish open-domain or multilingual scope understanding. Lexical rules were derived from the frozen ontology's evidence cues. Freeze this candidate before the full paired run; any later rule change requires a new experiment/ruleset version and must be documented.

## Files
- `rq1_controller/scope_classifier.py`
- `rq1_controller/tests/test_scope_classifier.py`
- `scope_dataset_audit_v0_2.csv`
- `README.md`

## Run
```bash
python -m unittest discover -s rq1_controller/tests -v
```
