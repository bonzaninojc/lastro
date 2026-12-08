"""Compare local retrieval and BGE-M3 on fixed, hand-authored questions."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.request import Request, urlopen

from app import ARTICLE, INDEX, OLLAMA, query_plan, research
from scripts.ingest import read
from scripts.prepare_lora import write_json


def embed(ollama, model, values):
    request = Request(ollama.rstrip("/") + "/api/embed",
                      data=json.dumps({"model": model, "input": values, "truncate": False}).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=180) as response:
        vectors = json.load(response)["embeddings"]
    if len(vectors) != len(values) or not all(vectors):
        raise ValueError("Resposta de embeddings incompleta")
    return vectors


def embeddings(args, ids):
    texts = ["\n".join(INDEX.passages[key][field] for field in ("title", "subtitle", "locator", "quote")) for key in ids]
    revision = hashlib.sha256(json.dumps([ids, texts, args.model], ensure_ascii=False).encode()).hexdigest()
    if args.cache.exists():
        cached = json.loads(args.cache.read_text())
        if cached["fingerprint"] == revision:
            return cached["vectors"]
    vectors = []
    for start in range(0, len(texts), 12):
        vectors.extend(embed(args.ollama, args.model, texts[start:start + 12]))
    write_json(args.cache, {"fingerprint": revision, "vectors": vectors})
    return vectors


def benchmark(args):
    ids = list(INDEX.passages)
    vectors = embeddings(args, ids)
    rows = []
    for case in read("bench-review.json"):
        question = case["question"]
        actual = research(question, previous=case.get("previous", ""))
        query = actual["trace"]["contextual_query"] or question
        plan = query_plan(query)
        expected = set(case["relevant"])
        rankings = {}
        timings = {}
        baseline = {}
        for method in ("lexical", "hybrid", "reranked"):
            start = perf_counter()
            baseline[method] = [source["id"] for source in INDEX.search(query, {}, limit=24, method=method, plan=plan)]
            timings[method] = (perf_counter() - start) * 1000
            rankings[method] = baseline[method][:5]
        start = perf_counter()
        vector = embed(args.ollama, args.model, [query])[0]
        allowed = set(baseline["reranked"]) if ARTICLE.search(query) else set(ids)
        dense = sorted(((key, sum(left * right for left, right in zip(vector, row))) for key, row in zip(ids, vectors) if key in allowed),
                       key=lambda item: (-item[1], item[0]))
        dense_rank = [key for key, _ in dense[:24]]
        timings["bge"] = (perf_counter() - start) * 1000
        rankings["bge"] = dense_rank[:5]
        for baseline_method in ("lexical", "reranked"):
            method = f"bge+{baseline_method}"
            start = perf_counter()
            scores = Counter()
            for order in (dense_rank, baseline[baseline_method]):
                for rank, key in enumerate(order, 1):
                    scores[key] += 1 / (12 + rank)
            rankings[method] = sorted(scores, key=lambda key: (-scores[key], key))[:5]
            timings[method] = timings["bge"] + timings[baseline_method] + (perf_counter() - start) * 1000
        cited = {key for claim in actual["claims"] for key in claim["citations"]}
        rows.append({"question": question, "expected_sources": sorted(expected), "expected_status": case.get("status"),
                     "status": actual["status"], "cited": sorted(cited), "rankings": rankings, "ms": timings})
    summary = {}
    for method in rows[0]["rankings"]:
        scored = [row for row in rows if row["expected_sources"]]
        recalls, ndcgs = [], []
        for row in scored:
            expected = set(row["expected_sources"])
            ranked = row["rankings"][method]
            recalls.append(len(expected.intersection(ranked)) / len(expected))
            gains = sum(1 / math.log2(i + 2) for i, key in enumerate(ranked) if key in expected)
            ideal = sum(1 / math.log2(i + 2) for i in range(min(5, len(expected))))
            ndcgs.append(gains / ideal)
        summary[method] = {"recall_at_5": round(sum(recalls) / len(recalls), 4),
                           "ndcg_at_5": round(sum(ndcgs) / len(ndcgs), 4),
                           "latency_median_ms": round(median(row["ms"][method] for row in rows), 2)}
    write_json(args.out, {"model": args.model, "rankings": summary, "cases": rows})
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ollama", default=OLLAMA)
    parser.add_argument("--model", default="bge-m3")
    parser.add_argument("--cache", type=Path, default=Path("runs/lastro-bge-embeddings.json"))
    parser.add_argument("--out", type=Path, default=Path("runs/dense-evaluation.json"))
    benchmark(parser.parse_args())
