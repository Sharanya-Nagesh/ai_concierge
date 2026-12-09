"""
AI Concierge research pilot: baseline retrieval smoke test.
Uses local Ollama only. This is a one-case technical smoke test, NOT the full
paired baseline-vs-proposed experiment.
"""
import argparse
import csv
import json
import math
import time
import urllib.request
from pathlib import Path

OLLAMA_URL = "http://localhost:11434/api"


def ollama_post(endpoint, payload):
    req = urllib.request.Request(
        f"{OLLAMA_URL}/{endpoint}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=180) as response:
        return json.loads(response.read().decode("utf-8"))


def embed(text, model):
    result = ollama_post("embed", {"model": model, "input": text})
    vectors = result.get("embeddings")
    if not vectors:
        raise RuntimeError(f"No embeddings returned by Ollama: {result}")
    return vectors[0]


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    return dot / (na * nb) if na and nb else 0.0


def chat(model, prompt, temperature=0):
    result = ollama_post(
        "chat",
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "options": {"temperature": temperature, "num_predict": 512},
        },
    )
    return result["message"]["content"]


def main():
    started = time.perf_counter()
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", required=True, help="Path to refined pilot CSV")
    parser.add_argument("--case", default="ST01_A", help="Smoke-test case ID")
    parser.add_argument("--model", default="qwen2.5:3b")
    parser.add_argument("--embedding-model", default="nomic-embed-text")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--run-id", default="pilot_v1_qwen25_3b_20261126")
    parser.add_argument("--output", default="research/baseline_smoke_test.csv")
    args = parser.parse_args()

    dataset = Path(args.dataset)
    if not dataset.exists():
        raise FileNotFoundError(f"Dataset not found: {dataset.resolve()}")

    with dataset.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    row = next((r for r in rows if r.get("test_case_id") == args.case), None)
    if row is None:
        raise ValueError(f"Case {args.case!r} not found. Check test_case_id in dataset.")

    history = row.get("conversation_history", "")
    query = row.get("test_query", "")
    # Treat each non-empty history line as a memory unit for this baseline prototype.
    memories = [line.strip() for line in history.splitlines() if line.strip()]
    if not memories:
        memories = [history.strip()] if history.strip() else []

    print(f"Case {args.case}: embedding query...", flush=True)
    query_vector = embed(query, args.embedding_model)
    ranked = []
    for index, memory in enumerate(memories, start=1):
        print(f"Embedding memory {index}/{len(memories)}...", flush=True)
        ranked.append((cosine(query_vector, embed(memory, args.embedding_model)), memory))
    ranked.sort(key=lambda item: item[0], reverse=True)
    selected = ranked[: max(1, args.top_k)]

    memory_context = "\n".join(f"- {memory}" for score, memory in selected)
    prompt = (
        "Answer the user's current question. Use the retrieved conversation memories "
        "only when relevant. Do not mention the retrieval process.\n\n"
        f"Retrieved memories:\n{memory_context or '(none)'}\n\n"
        f"Current question: {query}"
    )
    print("Calling Qwen for response...", flush=True)
    answer = chat(args.model, prompt, temperature=0)
    elapsed = round(time.perf_counter() - started, 2)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "run_id", "test_case_id", "condition", "model",
                "embedding_model", "top_k", "retrieved_memories",
                "response", "latency_note",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "run_id": args.run_id,
                "test_case_id": args.case,
                "condition": "baseline_smoke_test",
                "model": args.model,
                "embedding_model": args.embedding_model,
                "top_k": args.top_k,
                "retrieved_memories": " || ".join(m for _, m in selected),
                "response": answer,
                "latency_note": f"{elapsed} seconds (smoke test)",
            }
        )

    print(f"Smoke test complete for {args.case} in {elapsed} seconds")
    print(f"Output saved to: {output.resolve()}")
    print("\nRetrieved memories:")
    for score, memory in selected:
        print(f"  similarity={score:.4f}  {memory}")
    print("\nModel response:\n")
    print(answer)


if __name__ == "__main__":
    main()
