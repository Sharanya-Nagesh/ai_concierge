# Event Extractor v0.8 — Validation Record

## Changes

1. Removed automatic `REPLACE` inference based solely on a later turn containing a different value.
2. Added explicit update cues and a guarded negated-prior-value + new-same-dimension-value rule.
3. Preserved unqualified cross-turn conflicts as competing `SET` events.
4. Corrected ST02 phrase mapping to `response_length=concise` while preserving the distinct CF01 phrase mapping to `detail_level=concise`.
5. Reduced incidental matches for short explanations, short paragraphs, concise technical explanations, and bullet-format contexts.

## Unit/integration tests

Command:

```powershell
$env:PYTHONPATH = "$PWD/src"
python -m unittest discover -s src/rq1_controller/tests -v
```

Result: **138 tests passed; 0 failures; 0 errors.**

## Frozen 30-case ST/UP/CF audit

| Family | Cases | Diagnostic passes |
|---|---:|---:|
| ST | 10 | 10 |
| UP | 10 | 10 |
| CF | 10 | 10 |
| **Total** | **30** | **30** |

The extractor emitted 58 events across the 30 pilot cases. The 30-case audit reported 10/10 stable-preference matches, 10/10 explicit-update matches, and 10/10 conflict-preservation matches. UP target updates were marked `REPLACE`; CF competing values remained `SET` + `SET`.

Audit CSV: `outputs/regression/RQ1_ST_UP_CF_Regression_v0_8_Audit.csv`.

## Limitations

The audit is a small, hand-authored English pilot. Its 30/30 result is not a general-language accuracy estimate and does not evaluate downstream answer adherence, baseline top-k retrieval, statistical significance, or multilingual robustness. Keep v0.7 unchanged as the prior reference release; v0.8 is the candidate implementation pending researcher review. The full unit suite and frozen pilot audit were executed against this packaged working copy.
