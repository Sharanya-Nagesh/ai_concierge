# Evaluation Protocol

1. Run unit and integration tests.
2. Run the 40-case TM/SC acceptance harness with gold labels isolated to the evaluator.
3. Implement and test event extraction separately.
4. Run ST/UP/CF regression.
5. Calibrate baseline and proposed conditions to identical model and token budgets.
6. Run the fixed 70-case paired experiment.
7. Report per-case outputs, paired metrics, uncertainty, and error categories.

Any post-freeze change to deterministic rules must receive a new version and experiment identifier.
