"""Evaluate base and adapter with byte-identical prompts on the held-out split."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from app import validated
from scripts.prepare_lora import write_json


def run(model_path, adapter, examples, short_ids=False):
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    load_start = perf_counter()
    model, tokenizer = load(model_path, adapter_path=adapter)
    load_ms = (perf_counter() - load_start) * 1000
    results = []
    for item in examples:
        messages = item["messages"][:2]
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        started = perf_counter()
        response = generate(model, tokenizer, prompt=prompt, max_tokens=384, sampler=make_sampler(temp=0))
        elapsed = (perf_counter() - started) * 1000
        try:
            raw = json.loads(response)
        except ValueError:
            raw = None
        if short_ids and isinstance(raw, dict) and isinstance(raw.get("claims"), list):
            aliases = {str(number): source for number, source in enumerate(item["context"], 1)}
            for claim in raw["claims"]:
                if not isinstance(claim, dict):
                    continue
                ids = claim.get("source_ids")
                claim["citations"] = [
                    {"id": aliases[key]["id"], "quote": aliases[key]["quote"]} for key in ids
                ] if isinstance(ids, list) and all(isinstance(key, str) and key in aliases for key in ids) else []
        missing = raw.get("missing") if isinstance(raw, dict) else None
        schema_ok = isinstance(raw, dict) and isinstance(raw.get("claims"), list) and isinstance(missing, str)
        claims, rejected = validated(raw, item["context"]) if schema_ok else ([], 0)
        abstained = schema_ok and not raw["claims"] and bool(missing.strip())
        results.append({
            "id": item["id"], "question": item["question"], "expected": item["expected"],
            "context": item["sources"], "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "reference": item["claims"], "reference_missing": item["missing"], "raw": response,
            "claims_verified": claims, "rejected_claims": rejected if schema_ok else None,
            "schema_ok": schema_ok, "abstained": abstained, "elapsed_ms": round(elapsed, 2),
        })
        print(adapter or "base", item["id"], f"{elapsed:.0f} ms",
              f"verified={len(claims)} rejected={rejected} abstained={abstained}", flush=True)
    del model
    total = sum(len(row["claims_verified"]) + (row["rejected_claims"] or 0) for row in results)
    positives = [r for r in results if r["expected"] == "answered"]
    negatives = [r for r in results if r["expected"] == "insufficient"]
    return {
        "load_ms": round(load_ms, 2),
        "latency_median_ms": round(median(r["elapsed_ms"] for r in results), 2),
        "schema_valid": sum(r["schema_ok"] for r in results),
        "verified_claims": sum(len(row["claims_verified"]) for row in results),
        "emitted_claims_in_valid_json": total,
        "positive_with_verified_claim": sum(bool(r["claims_verified"]) for r in positives),
        "negative_correct_abstention": sum(r["abstained"] for r in negatives),
        "positive_false_abstention": sum(r["abstained"] for r in positives),
        "negative_with_verified_claim": sum(bool(r["claims_verified"]) for r in negatives),
        "examples": results,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="runs/qwen-1.5b")
    parser.add_argument("--adapter", default="runs/adapter")
    parser.add_argument("--contexts", type=Path, default=Path("runs/training/frozen.json"))
    parser.add_argument("--out", type=Path, default=Path("runs/comparison.json"))
    parser.add_argument("--short-ids", action="store_true")
    args = parser.parse_args()
    examples = json.loads(args.contexts.read_text(encoding="utf-8"))["test"]
    base = run(args.model, None, examples, args.short_ids)
    tuned = run(args.model, args.adapter, examples, args.short_ids)
    assert [r["prompt_sha256"] for r in base["examples"]] == [r["prompt_sha256"] for r in tuned["examples"]]
    write_json(args.out, {"base": base, "lora": tuned})


if __name__ == "__main__":
    main()
