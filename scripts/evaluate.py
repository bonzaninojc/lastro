"""Run the small retrieval and abstention regression suite."""
import argparse
import platform
from collections import Counter
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

from app import INDEX, MODEL, RANKINGS, demo, research, validated
from scripts.ingest import read
from scripts.prepare_lora import write_json


def evaluate(method, cases):
    results = []
    for case in cases:
        expected = set(case["relevant"])
        elapsed = []
        for _ in range(40):
            start = perf_counter()
            retrieved = INDEX.search(case["question"], case.get("filters", {}), limit=5, method=method)
            elapsed.append((perf_counter() - start) * 1000)
        ids = [source["id"] for source in retrieved]
        rank = next((i for i, item in enumerate(ids, 1) if item in expected), None)
        results.append({"id": case["id"], "expected": sorted(expected), "ranked": ids,
                        "recall_at_5": len(expected.intersection(ids)) / len(expected) if expected else None,
                        "reciprocal_rank": (1 / rank if rank else 0) if expected else None,
                        "latency_median_ms": median(elapsed)})
    scored = [row for row in results if row["recall_at_5"] is not None]
    return {
        "mean_recall_at_5": round(sum(row["recall_at_5"] for row in scored) / len(scored), 4),
        "mrr_at_5": round(sum(row["reciprocal_rank"] for row in scored) / len(scored), 4),
        "latency_median_ms": round(median(row["latency_median_ms"] for row in results), 4),
        "latency_p95_of_case_medians_ms": round(quantiles([row["latency_median_ms"] for row in results], n=100)[94], 4),
        "cases": results,
    }


def local_results(cases, mode):
    rows = []
    for case in cases:
        actual = research(case["question"], case.get("filters"), mode=mode)
        actual["sources"] = [source["id"] for source in actual["sources"]]
        cited = {key for claim in actual["claims"] for key in claim["citations"]}
        labels = case.get("expected_citations")
        rows.append({"id": case["id"], "question": case["question"], "expected": case["expected"],
                     "citation_set_matches": cited == set(labels) if labels is not None else None, **actual})
        if mode == "ollama":
            print(case["id"], actual["status"], f"{actual['elapsed_ms']:.0f} ms", flush=True)
    status = Counter(row["status"] for row in rows)
    return {"status": dict(status),
            "status_matches": sum(row["status"] == row["expected"] for row in rows),
            "false_abstentions": sum(row["expected"] in {"answered", "partial"} and row["status"] == "insufficient" for row in rows),
            "citation_set_matches": sum(row["citation_set_matches"] is True for row in rows),
            "citation_set_labeled": sum(row["citation_set_matches"] is not None for row in rows),
            "claims_with_snapshot_citation": sum(len(row["claims"]) for row in rows),
            "rejected_claims": sum(row["rejected"] for row in rows),
            "latency_median_ms": round(median(row["elapsed_ms"] for row in rows), 4),
            "cases": rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ollama", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    cases = read("retrieval_eval.json")
    if args.ollama:
        selected = [case for case in cases if case["id"] in {
            "r01", "r02", "r03", "r07", "r09", "r12", "r15",
        }]
        for case in selected:
            case["expected"] = "answered" if case["relevant"] else "insufficient"
        results = {"model": MODEL, **local_results(selected, "ollama")}
        write_json(args.out or Path("runs/ollama-final.json"), results)
        return
    assert demo()["status"] == "answered"
    source = INDEX.passages["cp64"]
    claim = {"text": "Afirmativa fictícia.", "citations": [{"id": "cp64", "quote": "texto adulterado"}]}
    assert validated({"claims": [claim]}, [source]) == ([], 1)
    claim["citations"][0]["quote"] = source["quote"]
    assert validated({"claims": [claim]}, [])[1] == 1
    assert INDEX.search("art. 64", {})[0]["id"] == "cp64"
    assert INDEX.search("art. 64", {"tribunal": "STJ", "kind": "legislacao"}) == []
    results = {
        "environment": {"python": platform.python_version(), "architecture": platform.machine()},
        "indexed_passages": len(INDEX.passages), "queries": len(cases), "positive_retrieval_queries": sum(bool(case["relevant"]) for case in cases),
        "retrieval": {method: evaluate(method, cases) for method in RANKINGS},
        "recorte": local_results(cases, "extractive"),
    }
    write_json(args.out or Path("runs/retrieval.json"), results)
    for method, row in results["retrieval"].items():
        print(method, row["mean_recall_at_5"], row["mrr_at_5"], row["latency_median_ms"])
    print(results["recorte"]["status_matches"], "/", len(cases), "estados esperados")


if __name__ == "__main__":
    main()
