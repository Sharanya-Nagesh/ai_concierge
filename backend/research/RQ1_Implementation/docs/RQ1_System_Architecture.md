# RQ1 System Architecture

The current integrated pilot is a deterministic pipeline over normalized preference-event records.

1. Event records are supplied to the lifecycle manager. In the present acceptance harness these records are manually annotated fixtures, not extracted automatically from raw conversation text.
2. The lifecycle manager computes effective event state using explicit lifecycle boundaries.
3. The scope classifier maps the current query to one or more ontology targets.
4. The scoped preference resolver applies matching active preferences, specificity, operation semantics and current-query constraints.
5. The integration adapter returns classification and resolution outputs for trace/evaluation.

Gold annotations are isolated in the evaluator and never passed to the controller pipeline.
