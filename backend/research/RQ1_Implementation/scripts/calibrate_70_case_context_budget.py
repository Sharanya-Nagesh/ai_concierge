"""Gold-blind context calibration for the 70-case RQ1 paired experiment.

Uses only the paired manifest's case_id, history and query. It constructs
baseline top-k evidence and proposed v0.8 state evidence, then measures prompt
per-case prompt-token deltas using Ollama's /api/generate prompt_eval_count. Calibration outputs
are technical diagnostics only and are not experiment responses or scores.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

from rq1_controller.experiment_adapters import (
    build_baseline_candidates,
    build_proposed_evidence,
)

OLLAMA_GENERATE = "/api/generate"
OLLAMA_EMBED = "/api/embeddings"
MODEL = "qwen2.5:3b"
EMBED_MODEL = "nomic-embed-text:latest"
MODEL_DIGEST = "357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b"
EMBED_DIGEST = "0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f"
SYSTEM_INSTRUCTION = (
    "Apply the user's relevant preferences when answering the current request. "
    "If no applicable preference is supplied, answer normally. Do not invent "
    "preferences or mention internal memory machinery."
)
MAX_EVIDENCE_TOKENS = 512
TOP_K = 5


def verify_installed_digests(base_url: str) -> None:
    request = urllib.request.Request(base_url.rstrip("/") + "/api/tags", method="GET")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not query Ollama /api/tags: {exc}") from exc
    models = {item.get("name"): item.get("digest") for item in payload.get("models", [])}
    actual_generation = models.get(MODEL)
    actual_embedding = models.get(EMBED_MODEL)
    if actual_generation != MODEL_DIGEST:
        raise RuntimeError(
            f"Generation model digest mismatch for {MODEL}: expected {MODEL_DIGEST}, "
            f"found {actual_generation}. Do not continue with a different model."
        )
    if actual_embedding != EMBED_DIGEST:
        raise RuntimeError(
            f"Embedding model digest mismatch for {EMBED_MODEL}: expected {EMBED_DIGEST}, "
            f"found {actual_embedding}. Do not continue with a different embedding model."
        )


def post_json(base_url: str, path: str, payload: Dict[str, Any], timeout: int = 180) -> Dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        base_url.rstrip("/") + path, data=data,
        headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Could not call Ollama endpoint {path}. Is Ollama running at {base_url}? "
            f"Original error: {exc}"
        ) from exc


def embed(base_url: str, text: str) -> List[float]:
    result = post_json(base_url, OLLAMA_EMBED, {"model": EMBED_MODEL, "prompt": text})
    vector = result.get("embedding")
    if not vector:
        raise RuntimeError(
            "Ollama did not return an embedding from /api/embeddings. "
            "Check the installed Ollama version and embedding model."
        )
    return [float(x) for x in vector]


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def retrieve_top_k(base_url: str, history: str, query: str, top_k: int) -> List[Dict[str, Any]]:
    candidates = build_baseline_candidates(history)
    if not candidates:
        return []
    qvec = embed(base_url, query)
    ranked = []
    for candidate in candidates:
        vec = embed(base_url, candidate["text"])
        ranked.append({
            **candidate,
            "similarity": cosine(qvec, vec),
        })
    # Stable tie-break: descending score, then chronological turn index.
    ranked.sort(key=lambda x: (-x["similarity"], x["turn_index"]))
    return ranked[:top_k]


def baseline_evidence(ranked: List[Dict[str, Any]]) -> str:
    if not ranked:
        return "No retrievable user preference statements were present."
    return "\n".join(
        f"[turn {item['turn_index']}; cosine={item['similarity']:.6f}] {item['text']}"
        for item in ranked
    )


def make_prompt(query: str, evidence: str) -> str:
    return (
        f"System instruction:\n{SYSTEM_INSTRUCTION}\n\n"
        f"Preference evidence:\n{evidence}\n\n"
        f"Current user request:\n{query}\n\n"
        "Respond directly to the current user request."
    )


def measure_prompt_tokens(base_url: str, prompt: str) -> int:
    result = post_json(base_url, OLLAMA_GENERATE, {
        "model": MODEL,
        "prompt": prompt,
        "stream": False,
        "raw": True,
        "keep_alive": "10m",
        "options": {"temperature": 0, "num_predict": 1},
    })
    count = result.get("prompt_eval_count")
    if count is None:
        raise RuntimeError(
            "Ollama response omitted prompt_eval_count; cannot perform token-based calibration."
        )
    return int(count)


def fit_evidence_to_budget(base_url: str, query: str, evidence: str,
                           base_prompt_tokens: int, budget: int) -> Tuple[str, int, int]:
    """Find the longest prefix whose measured prompt-token delta fits budget."""
    full_prompt = make_prompt(query, evidence)
    full_total = measure_prompt_tokens(base_url, full_prompt)
    full_delta = max(0, full_total - base_prompt_tokens)
    if full_delta <= budget:
        return evidence, full_total, full_delta

    low, high = 0, len(evidence)
    best_text, best_total, best_delta = "", base_prompt_tokens, 0
    while low <= high:
        mid = (low + high) // 2
        candidate = evidence[:mid]
        total = measure_prompt_tokens(base_url, make_prompt(query, candidate))
        delta = max(0, total - base_prompt_tokens)
        if delta <= budget:
            best_text, best_total, best_delta = candidate, total, delta
            low = mid + 1
        else:
            high = mid - 1
    return best_text, best_total, best_delta


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default="outputs/paired_experiment/RQ1_70_case_trial_manifest_v0_1.csv")
    parser.add_argument("--output", default="outputs/paired_experiment/RQ1_70_case_context_calibration_v0_1.csv")
    parser.add_argument("--base-url", default="http://localhost:11434")
    parser.add_argument("--evidence-budget", type=int, default=MAX_EVIDENCE_TOKENS)
    parser.add_argument("--top-k", type=int, default=TOP_K)
    args = parser.parse_args()

    if args.evidence_budget <= 0:
        raise ValueError("--evidence-budget must be positive")

    with Path(args.manifest).open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    by_case: Dict[str, Dict[str, str]] = {}
    for row in rows:
        case_id = row["case_id"]
        current = {
            "conversation_history": row["conversation_history"],
            "test_query": row["test_query"],
            "input_sha256": row["input_sha256"],
        }
        if case_id in by_case and by_case[case_id] != current:
            raise ValueError(f"Manifest pair inputs differ for case_id={case_id}")
        by_case[case_id] = current

    output_rows = []
    for index, (case_id, item) in enumerate(sorted(by_case.items()), start=1):
        history, query = item["conversation_history"], item["test_query"]

        # Measure empty-evidence overhead using this exact query. A generic
        # probe query would bias evidence-token deltas when query lengths differ.
        base_tokens = measure_prompt_tokens(args.base_url, make_prompt(query, ""))

        ranked = retrieve_top_k(args.base_url, history, query, args.top_k)
        base_ev = baseline_evidence(ranked)
        proposed = build_proposed_evidence(history, query)
        proposed_ev = proposed["evidence_text"]

        for condition, evidence in (("A", base_ev), ("B", proposed_ev)):
            fitted, total_tokens, evidence_tokens = fit_evidence_to_budget(
                args.base_url, query, evidence, base_tokens, args.evidence_budget
            )
            output_rows.append({
                "case_id": case_id,
                "condition_code": condition,
                "input_sha256": item["input_sha256"],
                "model": MODEL,
                "model_digest": MODEL_DIGEST,
                "embedding_model": EMBED_MODEL,
                "embedding_digest": EMBED_DIGEST if condition == "A" else "",
                "ollama_prompt_eval_count": total_tokens,
                "estimated_evidence_token_delta": evidence_tokens,
                "evidence_budget": args.evidence_budget,
                "evidence_sha256": sha256(fitted),
                "evidence_text": fitted,
                "baseline_top_k": args.top_k if condition == "A" else "",
                "proposed_scope_status": proposed["scope_status"] if condition == "B" else "",
                "proposed_scope_targets": json.dumps(proposed["scope_targets"]) if condition == "B" else "",
                "proposed_active_event_count": proposed["active_event_count"] if condition == "B" else "",
                "proposed_needs_clarification": proposed["needs_clarification"] if condition == "B" else "",
                "calibration_only": True,
            })
        print(f"[{index}/{len(by_case)}] calibrated {case_id}")
        time.sleep(0.05)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(output_rows[0].keys()) if output_rows else []
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(output_rows)

    print(f"Calibration rows: {len(output_rows)} ({len(by_case)} cases x 2 conditions)")
    print(f"Evidence-token budget: {args.evidence_budget}")
    print(f"Output: {output}")
    print("Calibration only: no scored responses generated; no gold files read.")


if __name__ == "__main__":
    main()
