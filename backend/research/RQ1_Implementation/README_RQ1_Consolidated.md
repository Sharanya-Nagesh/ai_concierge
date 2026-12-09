# AI Concierge RQ1 Implementation — Consolidated README

**Project:** RQ1 Preference-State Controller  
**Latest event extractor:** `rq1-event-extractor-v0.8`  
**Package type:** Consolidated project guide and version history  
**Repository root:** `RQ1_Implementation/`

This README consolidates the supplied README files and incremental-package instructions for the RQ1 implementation. It preserves the version-specific changes, installation paths, test commands, audit commands, and research/data-handling boundaries in one place.

---

## 1. Project purpose

RQ1 investigates whether a lightweight preference-state controller can resolve user preferences across conversations more effectively than conventional top-k retrieval, under controlled conditions.

The proposed controller combines:

1. Preference event extraction.
2. Preference lifecycle management.
3. Scope classification.
4. Scoped preference resolution.
5. Conversation-level integration.
6. Trace logging and regression evaluation.

The implementation is developed incrementally. Each versioned ZIP is a patch for the existing repository unless explicitly described as a clean consolidated package. Preserve the repository's established folder structure when applying patches.

## 2. Current project structure

The RQ1 project uses the following established areas:

```text
RQ1_Implementation/
├── config/                 # Frozen ontology, lifecycle, dimensions, experiment settings
├── data/
│   ├── original/           # Original pilot CSV — read-only
│   └── gold/               # Corrected gold workbook — evaluation only
├── docs/                   # Specifications, architecture, validation and audit reports
├── src/
│   └── rq1_controller/     # Extractor, lifecycle, classifier, resolver, integration and tests
├── scripts/                # Audit and acceptance runners
├── tests/                  # Additional repository-level tests, where applicable
├── outputs/
│   └── regression/         # Regression audit CSVs and generated evaluation outputs
├── archive/                # Historical snapshots, if maintained in the project
├── requirements.txt
├── run_tests.ps1
└── run_acceptance.ps1
```

Do not introduce an alternate folder structure when applying incremental files. Copy each file to the matching relative path in the existing project.

## 3. Quick start — Windows PowerShell

Open PowerShell in the `RQ1_Implementation` project root.

Check Python and install the project's declared dependencies:

```powershell
py --version
py -m pip install -r requirements.txt
```

Run the project's helper scripts if they are present:

```powershell
.\run_tests.ps1
.\run_acceptance.ps1
```

If PowerShell blocks script execution, run the equivalent commands directly:

```powershell
$env:PYTHONPATH = "$PWD/src"
py -m unittest discover -s src/rq1_controller/tests -p "test_*.py" -v
py scripts/run_40_case_acceptance.py
```

If script execution is disabled for the current terminal, a temporary process-only policy can be used:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
```

Do not change the machine-wide execution policy just to run the project scripts.

## 4. Current event extractor — v0.8

The latest supplied extractor patch is **v0.8**. Apply the v0.8 files to the existing repository while preserving their relative paths.

### 4.1 Files changed or added by v0.8

Replace:

```text
src/rq1_controller/event_extractor.py
```

Add:

```text
src/rq1_controller/tests/test_event_extractor_v0_8.py
scripts/run_v08_st_up_cf_audit.py
docs/RQ1_Event_Extraction_Spec_v0_8.md
docs/RQ1_Event_Extractor_v0_8_Validation.md
outputs/regression/RQ1_ST_UP_CF_Regression_v0_8_Audit.csv
```

Update the historical test expectations to match the v0.8 specification:

```text
src/rq1_controller/tests/test_event_extractor_v0_3.py
src/rq1_controller/tests/test_event_extractor_v0_7.py
```

The v0.8 incremental ZIP is a patch, not a replacement project package. Do not overwrite `data/original/` or `data/gold/`.

### 4.2 v0.8 behavior

The v0.8 changes address the operation-semantics problem identified by the earlier ST/UP/CF audit:

- A later turn alone is not sufficient evidence to mark an event as `REPLACE`.
- Explicit replacement language produces `REPLACE`.
- Unqualified conflicting preferences remain competing `SET` events.
- Conflicting active values should be surfaced by the resolver as ambiguous rather than silently overwriting one another.
- The `concise answers` dimension mapping was corrected for the ST02 pilot case, according to the v0.8 validation record.
- Gold annotations remain evaluation-only; they are not extractor inputs.

### 4.3 Run the full unit-test suite

From the project root:

```powershell
$env:PYTHONPATH = "$PWD/src"
python -m unittest discover -s src/rq1_controller/tests -v
```

The v0.8 development run reported **137 tests passed**. Re-run the command on the local integrated repository and use the local terminal output as the authoritative result for that copy.

### 4.4 Run the v0.8 30-case ST/UP/CF audit

```powershell
$env:PYTHONPATH = "$PWD/src"

python scripts/run_v08_st_up_cf_audit.py `
  --dataset data/original/Preference_Memory_Refined_Pilot_Dataset.csv `
  --output outputs/regression/RQ1_ST_UP_CF_Regression_v0_8_Audit.csv
```

The v0.8 development audit reported:

| Case family | Diagnostic result |
|---|---:|
| ST — stable preferences | 10/10 |
| UP — explicit updates | 10/10 |
| CF — competing preferences | 10/10 |
| **Total** | **30/30** |

The 30/30 result is a diagnostic result on the frozen, hand-authored English pilot. It is not a general-language accuracy guarantee or proof of superiority over top-k retrieval.

## 5. Event extraction contract and history-aware use

The extractor is designed to process explicit, supported preference statements from user-authored turns. Unsupported or ambiguous statements should be handled conservatively, including abstention where appropriate.

For history-aware extraction, process each user turn separately and pass accumulated prior extracted events to the next call. Do not concatenate separate turns if the evaluation requires cross-turn operation semantics.

Illustrative caller pattern:

```python
first = extractor.extract(
    first_user_turn,
    source_turn=1,
)

second = extractor.extract(
    second_user_turn,
    source_turn=2,
    prior_events=first["events"],
)
```

Operation semantics:

| Conversation evidence | Expected operation |
|---|---|
| A preference is stated for the first time | `SET` |
| A later preference explicitly replaces an earlier one | `REPLACE` |
| A later turn states a conflicting preference without explicit replacement evidence | Preserve both as competing `SET` events |
| A preference is explicitly removed | `CLEAR`, where supported by the specification |
| A temporary preference is scoped to a task/session/artifact | Preserve the lifecycle metadata supplied by the caller |

A resolver should not silently select between unresolved competing active values at the same applicable scope and rank; it should surface ambiguity or request clarification according to the resolver specification.

## 6. Component history and incremental updates

The following table consolidates the supplied incremental README instructions. It is a version history, not a recommendation to reinstall every historical version over the current v0.8 implementation.

| Component / version | Main contents or purpose | Focused test / execution |
|---|---|---|
| Event Extractor v0.2 | Replacement-scope handling; optional `prior_events` supports antecedent-aware scope inheritance | `python -m unittest discover -s src/rq1_controller/tests -p "test_event_extractor_v0_2.py" -v` |
| Event Extractor v0.3 | Pilot ontology coverage for detail level, step format, language complexity, code/explanation order, explanation order, units, addressing style, solution style, explanation style, knowledge level and example domain; distinguishes `detail_level` from `response_length`, and `step_format` from `comparison_format` | `python -m unittest discover -s src/rq1_controller/tests -p "test_event_extractor_v0_3.py" -v` |
| Event Extractor v0.4 | Targeted extraction rules and regression coverage | `python -m unittest discover -s src/rq1_controller/tests -p "test_event_extractor_v0_4.py" -v` |
| Event Extractor v0.5 | Deduplication and turn-aware cross-turn handling; caller passes accumulated prior events | `python -m unittest discover -s src/rq1_controller/tests -p "test_event_extractor_v0_5.py" -v` |
| Event Extractor v0.6 | Additional preference dimensions and targeted extraction fixes | `python -m unittest discover -s src/rq1_controller/tests -p "test_event_extractor_v0_6.py" -v` |
| Event Extractor v0.7 | Updated extractor and legacy-test alignment; v0.7 development package reported 129 passing tests | `python -m unittest discover -s src/rq1_controller/tests -v` |
| Event Extractor v0.8 | Explicit replacement evidence, preservation of unqualified competing SET events, and v0.8 ST/UP/CF audit | Full suite and `run_v08_st_up_cf_audit.py` commands in Section 4 |
| Event-to-Resolution Pipeline v0.1 | Adds `conversation_controller.py`, its tests and pipeline documentation; integrates existing extractor, lifecycle manager, scope classifier, resolver and adapter | `python -m unittest discover -s src/rq1_controller/tests -p "test_conversation_controller.py" -v` |
| Trace Logger v0.1 | Adds `trace_logger.py`, tests and specification; no third-party dependencies required by the supplied README | `python -m unittest discover -s src/rq1_controller/tests -p "test_trace_logger.py" -v` |
| Trace Integration v0.1 | Adds `traced_controller.py` and its integration test; raw query text is excluded from traces by default | `$env:PYTHONPATH = "$PWD/src;$PWD"` then `python -m unittest discover -s . -p "test_traced_controller.py" -v` |
| ST/UP/CF Audit v0.1 | Initial diagnostic audit harness, test and specification/results documents | `python -m unittest discover -s tests -p "test_regression_audit.py" -v`, then `python scripts/run_st_up_cf_audit.py --dataset data/original/Preference_Memory_Refined_Pilot_Dataset.csv` |
| ST/UP/CF Audit v0.2 | Turn-aware v0.5 extractor diagnostic rerun; includes runner, per-case CSV and results report | Runner: `scripts/run_v05_st_up_cf_audit.py` |
| ST/UP/CF Audit v0.7 | v0.7 audit runner, CSV and report | `python scripts/run_v07_st_up_cf_audit.py --dataset data/original/Preference_Memory_Refined_Pilot_Dataset.csv --output outputs/regression/RQ1_ST_UP_CF_Regression_v0_7_Audit.csv` |

### 6.1 Historical v0.7 audit interpretation

The v0.7 audit reported:

| Family | Diagnostic passes | Finding |
|---|---:|---|
| ST | 9/10 | ST02 dimension mapping mismatch |
| UP | 10/10 | Explicit updates detected with `REPLACE` |
| CF | 0/10 | Both values extracted, but later conflicting values were incorrectly marked `REPLACE` rather than retained as competing `SET` events |
| **Total** | **19/30** | **11 strict semantic failures** |

The v0.8 changes were made to address the operation-semantics and ST02 issues found in this earlier audit. Retain the v0.7 CSV and report as historical evidence; do not overwrite them with v0.8 outputs.

## 7. Other supplied component instructions

### 7.1 Event Extractor v0.2 — prior event context

The v0.2 patch replaces the v0.1 extractor, adds five regression tests and documents the replacement-scope rule. Its optional `prior_events` argument supports antecedent-aware scope inheritance. Existing callers that omit it retain standalone v0.1 behavior.

### 7.2 Event-to-Resolution Pipeline v0.1

The pipeline increment adds:

```text
src/rq1_controller/conversation_controller.py
src/rq1_controller/tests/test_conversation_controller.py
docs/RQ1_Event_to_Resolution_Pipeline_v0_1.md
```

It imports the existing extractor, lifecycle manager, scope classifier, resolver and integration adapter. Do not replace those modules with local verification copies from the pipeline package.

### 7.3 Trace Logger v0.1

The trace logger increment adds:

```text
src/rq1_controller/trace_logger.py
src/rq1_controller/tests/test_trace_logger.py
docs/RQ1_Trace_Logger_Spec_v0_1.md
```

No third-party dependencies are required by the supplied trace-logger README.

### 7.4 Trace Integration v0.1

The trace integration increment adds `traced_controller.py` and `test_traced_controller.py`. The supplied instructions allow `traced_controller.py` to be placed at the project root next to the README, or its import path to be adjusted as appropriate.

Raw user query text is excluded from traces by default. Set `include_query_text=True` only for controlled debugging with appropriate data handling.

### 7.5 Initial ST/UP/CF audit v0.1

The initial audit harness adds:

```text
scripts/run_st_up_cf_audit.py
tests/test_regression_audit.py
docs/RQ1_ST_UP_CF_Regression_Audit_Spec_v0_1.md
docs/RQ1_ST_UP_CF_Regression_Audit_Results_v0_1.md
```

The detailed CSV is an evaluation artifact and may be retained under `outputs/regression/`.

## 8. Data integrity and evaluation separation

These rules apply to all RQ1 extraction and audit work:

1. `data/original/Preference_Memory_Refined_Pilot_Dataset.csv` is read-only. Do not edit, overwrite, normalize in place, or regenerate it.
2. `data/gold/` contains corrected gold annotations. Treat these as evaluation-only.
3. The extractor/controller receives conversation text, not gold fields.
4. Gold fields such as `preference_key` and `expected_active_value` may be accessed only after extraction for scoring and error analysis.
5. Audit outputs belong under `outputs/` or `outputs/regression/`; preserve earlier versioned outputs for comparison.
6. Keep the original dataset checksum record in `data/original/SHA256SUMS.txt` intact.
7. Do not describe manually annotated event-fixture acceptance as raw-text extraction accuracy.

## 9. Evaluation boundaries and research claims

The supplied clean-package README distinguishes the 40-case TM/SC acceptance evaluation from raw event extraction:

- The 40-case TM/SC acceptance evaluation uses manually annotated event fixtures.
- It validates downstream integration and scope/lifecycle behavior for those fixtures.
- It does **not** measure event-extraction accuracy on raw dataset histories.
- It is not the fixed 70-case paired comparison.
- It does not establish superiority over conventional top-k retrieval.

Likewise, the 30-case ST/UP/CF audit is a small, hand-authored English pilot diagnostic. It does not evaluate final answer adherence, baseline top-k performance, LLM response quality, or statistical significance. It does not establish general-language accuracy.

Do not conflate:
- unit-test pass rates,
- manually annotated fixture acceptance,
- raw-text event extraction diagnostics,
- and the final paired experiment.

They answer different research questions.

## 10. Recommended next research step

After locally confirming the v0.8 full test suite and 30-case audit, perform a **70-case paired experiment readiness check** before running the experiment.

The readiness check should confirm that baseline and proposed-controller arms use:

- the same conversations and user-turn boundaries,
- the same local LLM and model configuration,
- the same context/token budget,
- equivalent information access and evaluation conditions,
- the same frozen evaluation specification,
- and the same outcome metrics.

Keep baseline and proposed runs separate. Do not expose gold annotations to either controller arm. Freeze the experiment configuration before generating results.

---

## 11. Quick command reference

Run all controller unit tests:

```powershell
$env:PYTHONPATH = "$PWD/src"
python -m unittest discover -s src/rq1_controller/tests -v
```

Run only v0.8 extractor tests:

```powershell
$env:PYTHONPATH = "$PWD/src"
python -m unittest discover -s src/rq1_controller/tests -p "test_event_extractor_v0_8.py" -v
```

Run the v0.8 ST/UP/CF audit:

```powershell
$env:PYTHONPATH = "$PWD/src"
python scripts/run_v08_st_up_cf_audit.py `
  --dataset data/original/Preference_Memory_Refined_Pilot_Dataset.csv `
  --output outputs/regression/RQ1_ST_UP_CF_Regression_v0_8_Audit.csv
```

Run the 40-case TM/SC acceptance evaluator, if present in the repository:

```powershell
$env:PYTHONPATH = "$PWD/src"
py scripts/run_40_case_acceptance.py
```

**Current version guidance:** Use v0.8 as the latest event-extractor patch described by this README. Keep older versions and audit outputs as historical records; do not layer historical extractor patches over v0.8.
