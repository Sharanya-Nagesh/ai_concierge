# RQ1 Event Extraction Specification v0.4

## Purpose
Incremental deterministic lexical coverage corrections based on the 30-case ST/UP/CF diagnostic audit.

## Changes from v0.3
- Adds pilot dimensions/values for `short_paragraphs`, `complete_solution`, `full_explanation`, `intermediate`, `bullet_list`, `informal`, `no_table`, and `technical_detail`.
- Retains both conflicting values as separate `SET` events; conflict adjudication remains the resolver's responsibility.
- Prevents incidental phrases such as “Python code examples” and “metric units in examples” from creating `include_example` preferences.
- For negative table instructions, emits `no_table` rather than both `table` and `no_table`.

## Scope and limitations
This is pilot-ontology lexical coverage, not open-domain or multilingual validation. It does not itself decide conflicts, nor does it establish UP supersession correctness across turns. Replacement operation and antecedent/scope inheritance remain governed by the existing extractor logic and must be tested in the integrated pipeline.

## Evaluation hygiene
The extractor receives conversation text only. Expected dimensions/values and audit labels remain evaluation-only.
