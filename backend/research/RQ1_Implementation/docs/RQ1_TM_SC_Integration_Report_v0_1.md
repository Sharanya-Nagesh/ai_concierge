# RQ1 Integrated Pipeline — TM/SC Acceptance Report v0.1

## Result

| Measure | Result |
|---|---:|
| TM acceptance cases | 20/20 passed |
| SC acceptance cases | 20/20 passed |
| Total | **40/40 passed** |
| Unit + integration tests | **43/43 passed** |

The 40-case evaluator uses the corrected gold overlay workbook. The controller itself receives no expected-value, expected-scope, or expected-behaviour fields. The case-level result CSV records the expected and actual outputs separately for evaluator review.

## Components integrated

1. **Scope classifier v0.2** — classifies the current query against the finite pilot target ontology.
2. **Lifecycle manager v0.1** — transitions temporary events to consumed/expired states using explicit boundaries. The pilot-only generic expiry marker is invoked only with `source="test_harness"`.
3. **Scoped preference resolver v0.1** — applies only matching target scopes, handles parent/child specificity, excludes inactive events, and supports current-query constraints.
4. **Integration adapter** — passes normalized active events to the resolver and restores operation/evidence metadata omitted from the lifecycle manager's frozen event dataclass.

## TM findings

All ten temporary override cases applied the temporary value while their lifecycle was active. All ten post-expiry probes restored the stable underlying value. Lifecycle history remains preserved after expiry.

## SC findings

All ten in-scope cases selected the appropriate specialized target value. All ten paired outside-scope cases selected the appropriate other-target/default value or explicit current-query constraint. The explicit simple-prose instruction defeated the stored numbered-list preference in SC10_OUT.

## Critical limitation: event extraction is still manual

The acceptance harness uses manually annotated normalized event fixtures derived from the case histories. It validates the interaction of lifecycle, scope classification, and resolution; it does **not** validate automatic extraction of multiple preferences, operations, dimensions, values, or lifecycle boundaries from raw conversation text. The 40/40 score must not be presented as end-to-end extraction accuracy.

## What remains before the paired experiment

1. Implement and independently test deterministic event segmentation/extraction for the pilot cases.
2. Add extraction acceptance tests for SET, REPLACE, TEMPORARY_OVERRIDE, CLEAR, dimension/value normalization, evidence spans, and lifecycle boundary mapping.
3. Run ST/UP/CF regression against the frozen expected behaviour.
4. Calibrate baseline and proposed conditions to the same prompt/context and generation-token budgets.
5. Only then execute the fixed 70-case paired experiment and report paired metrics with uncertainty and error categories.

## Reproducibility

Run from the package root:

```bash
python -m unittest discover -s rq1_controller/tests -v
python run_40_case_acceptance.py
```

The source CSV was not modified. The prior audit recorded its SHA-256 as:

`c7b8cfe7bc3f0f26b33edc3e1e3a4da92dc89b847efeccb40a4c7eabaeb74796`
