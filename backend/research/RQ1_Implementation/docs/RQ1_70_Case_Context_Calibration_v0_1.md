# RQ1 70-Case Context Calibration v0.1

## Status

This is a non-scored technical calibration step. It does not generate experimental
responses, calculate outcome metrics, read the gold workbook, or change the
original dataset or paired manifest.

## Frozen local runtime

- Ollama: `0.40.21`
- Generation model: `qwen2.5:3b`
- Generation digest: `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`
- Quantization: `Q4_K_M`
- Model context length: `32768`
- Embedding model: `nomic-embed-text:latest`
- Embedding digest: `0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f`

The script records the digests as the user's reported local model metadata. Verify
them again before the scored run.

## Conditions constructed

### A — top-k retrieval baseline

1. Split newline-delimited user-only history into user turns.
2. Embed each turn and the current query using `nomic-embed-text:latest`.
3. Rank by cosine similarity.
4. Select up to top-k=5; ties are broken by chronological turn index.
5. Preserve the original text of selected turns in the evidence payload.

### B — proposed controller

1. Split history into chronological user turns.
2. Feed each turn to the existing `RQ1ConversationController`.
3. Use extractor v0.8, existing lifecycle manager, scope classifier and resolver.
4. Resolve against the current query.
5. Serialize resolved values, ambiguity state and available source provenance.

No lifecycle expiry is inferred. No evaluation labels, gold values, expected behaviors,
or annotator notes are passed to either condition.

## Token measurement

The script uses Ollama's `/api/generate` response field `prompt_eval_count` with
`num_predict=1` and temperature 0. It measures the full prompt, then subtracts
the token count for a fixed empty-evidence probe prompt. This is an operational
evidence-token delta, not a separately exposed tokenizer count; tokenization
boundaries can make subtraction approximate.

A predeclared evidence cap defaults to 512 measured token-delta units. When a
payload exceeds the cap, the script finds the longest prefix that fits by
re-measuring prompt token counts. This prefix truncation is deterministic but
can cut a text line; inspect calibration outputs before freezing the final
serialization policy. Do not silently change the cap after looking at outcome
scores (no outcome scores exist at this stage).

The script makes non-scored prompt-evaluation calls and discards generated
one-token completions. It does not save those completions.

## Output

`outputs/paired_experiment/RQ1_70_case_context_calibration_v0_1.csv`

Two rows per case, 140 rows total. The CSV includes input and evidence hashes,
condition, model identifiers, prompt token counts, evidence budget and the
calibration-only marker.

## Known limitations / checks before the scored run

- The history parser treats unprefixed non-empty lines as user turns because the
  pilot dataset is user-history-only. It excludes lines prefixed Assistant,
  System, or Tool.
- This pilot is English-language and finite-ontology. It does not establish
  multilingual extraction performance.
- `prompt_eval_count - empty-evidence prompt_eval_count` is an operational
  estimate of evidence-token contribution, not an exact standalone token count.
- Prefix truncation can remove part of a final line. Review truncated payloads.
  A subsequent version should use whole-item packing if truncation is observed.
- Confirm the installed model digests still match the frozen values before
  running scored trials.
- The script currently selects top-k=5. The `--top-k` argument is metadata only
  in v0.1; change the constant and retrieval implementation together in a
  separately versioned revision if a different k is approved.
