# RQ1 70-Case Paired Experiment Protocol v0.1

## 1. Purpose and status

This protocol prepares the frozen 70-case dataset for a paired comparison of:

- **Condition A — baseline:** conventional top-k retrieval over the conversation history.
- **Condition B — proposed:** the v0.8 preference-event extractor followed by lifecycle, scope classification and scoped preference resolution.

The protocol is a preparation and calibration specification. It does **not** claim that the experiment has run, that the two conditions are calibrated, or that either condition is superior.

## 2. Dataset and unit of analysis

- Source: `data/original/Preference_Memory_Refined_Pilot_Dataset.csv`.
- Expected source size: 70 unique `test_case_id` rows.
- Unit of analysis: one case, with one output from each condition.
- Paired sample size: 70 case pairs / 140 condition outputs.
- The source includes 50 `main`, 10 `after_temporary_scope`, and 10 `outside_preference_scope` cases.
- Original CSV and `data/gold/RQ1_Implementation_Readiness_and_Corrected_Gold_v0_2.xlsx` are immutable.

The manifest generator uses an explicit input-column allowlist only: `test_case_id`, `evaluation_phase`, `conversation_history`, and `test_query`. Gold labels, expected values, expected behavior, annotator notes, and pre-existing response/evaluation columns are not read or copied into model-facing trial rows.

## 3. Paired-input invariants

For each case, both conditions must receive exactly the same:

1. user-authored conversation history;
2. current test query;
3. user-turn boundaries and chronological order;
4. model identifier and model version;
5. generation settings and maximum output-token budget;
6. outer response-generation prompt, except for the clearly specified memory-evidence payload supplied by the condition.

The same conversation evidence must be available to both arms. The baseline may rank and select history snippets; the proposed method may transform the history into structured preference state. Neither arm may access gold labels.

## 4. Model and inference controls

The intended local model for initial calibration is `qwen2.5:3b`, subject to confirming the exact installed Ollama model identifier. Use the same model digest for both arms. Record the Ollama version, model digest, prompt-template hash, temperature, top-p, context limit, maximum generation tokens, and runtime date in the run metadata.

Use deterministic decoding where supported (temperature 0). Do not change model, prompt, extraction rules, scope rules, lifecycle rules, or resolver rules after the protocol is frozen. Any necessary change requires a new version and a new experiment identifier; do not silently mix versions within the 70 pairs.

## 5. Context-budget calibration (must precede the primary run)

The context budget is **not yet calibrated**. Before the primary run:

1. Fix one total evidence-token budget available to each condition.
2. Count tokens using the tokenizer associated with the selected model (or the model server's reported token counts, consistently).
3. For baseline, select top-k history snippets under the fixed evidence budget; document the retrieval scoring method, chunking rule, k, and tie-break rule.
4. For proposed, serialize the resolved active preference state and necessary provenance under the same evidence-token budget; document truncation and ordering rules.
5. Use the same shared response-generation instruction and generation-token limit for both conditions.
6. Run a small technical calibration on cases excluded from the primary 70-case evaluation, or use non-scored dry runs that are not included in outcome analysis. Do not tune on primary gold outcomes.
7. Freeze the resulting configuration before generating scored responses.

A token budget must be reported as measured tokens, not estimated character counts. If exact token parity cannot be achieved, use a predeclared maximum budget and report actual per-case evidence-token counts for both arms.

## 6. Condition construction

### Baseline

- Treat each user-authored preference-bearing utterance/line as a retrievable history item; preserve its original wording and turn order.
- Rank candidate items against the current query using the predeclared retrieval method.
- Select top-k items subject to the evidence-token budget.
- Do not apply hidden hand-coded conflict resolution or gold-informed selection.

### Proposed

- Process user-authored turns in chronological order using `rq1-event-extractor-v0.8`.
- Preserve turn boundaries and pass accumulated prior extracted events for cross-turn operation handling.
- Apply lifecycle transitions only where the dataset/query supplies an explicit boundary supported by the implementation; do not infer expiry from vague chronology.
- Classify the current query with the frozen scope classifier and resolve using the frozen resolver.
- Serialize only the resolved state, ambiguity/clarification status, and necessary trace/provenance within the same evidence-token budget.
- Do not pass gold labels, expected values, or evaluator overlays to the controller.

## 7. Output and evaluator separation

Each condition must produce:

- raw assistant response;
- condition code and case ID;
- selected/serialized evidence payload (stored separately from the model prompt where possible);
- measured evidence-token count and generation-token count;
- model digest and decoding settings;
- run timestamp and software/configuration versions.

The evaluator joins model outputs to gold only after both arms have completed. Keep condition identity blinded during manual quality adjudication where practical. Preserve raw outputs; corrections must be recorded as separate adjudication data, never by overwriting model responses.

## 8. Primary and secondary outcomes

Primary outcome: **current-preference adherence**, scored per case as whether the response follows the evaluator's adjudicated active preference for the requested dimension and scope.

Secondary outcomes:

- stale-memory influence (whether a superseded/expired/out-of-scope preference improperly affects the response);
- update correctness for explicit updates and unresolved conflicts;
- clarification correctness for ambiguous conflicts;
- scope leakage (applying a preference outside its intended scope);
- response quality / task correctness, assessed separately from preference adherence.

Report each metric per condition and the paired difference. For binary outcomes, report paired discordant counts and use an exact McNemar test; provide a confidence interval for the paired difference. Report raw numerators and denominators. Do not infer broad multilingual performance from this English pilot.

## 9. Exclusions and missing outputs

Predeclare technical failure handling before the scored run. A failed call may be retried only under the same settings and a documented retry policy. Retain failed attempts in the run log. Do not drop a difficult case based on its outcome. If one arm is missing after the retry policy, report the pair as incomplete and provide both complete-pair and all-attempt counts.

## 10. Current readiness gates

- v0.8 unit suite: user-reported 138/138 passed.
- 40-case TM/SC integration acceptance: user-reported 40/40 passed.
- 70-case source rows: 70 present in the original CSV.
- Gold isolation: enforced by the manifest generator's input-column allowlist.
- Model digest confirmation: pending.
- Retrieval algorithm and top-k calibration: pending.
- Equal evidence-token budget: pending.
- Frozen paired output runner and evaluator: pending.
- Primary 70-case experiment: not yet run.

## 11. Reproducibility artifacts

The manifest is generated by `scripts/prepare_70_case_paired_manifest.py` and written to `outputs/paired_experiment/RQ1_70_case_trial_manifest_v0_1.csv`. The default random seed is 20261209 and randomizes the order of the two condition codes within each pair. The manifest is a run-order scaffold, not a model-output file and not an evaluation result.
