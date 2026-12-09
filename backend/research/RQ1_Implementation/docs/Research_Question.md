# RQ1 — Research Question

Under the same local LLM and context budget, does a lightweight preference-state controller outperform conventional top-k retrieval in resolving user preferences across conversations?

## Conditions
- Baseline: conventional top-k retrieval.
- Proposed: preference-state controller with supersession, scope and expiry handling, and clarification for unresolved conflicts.

## Primary experimental constraint
Both conditions must receive equivalent conversation evidence and be evaluated under matched model, prompt/context and generation-token budgets.
