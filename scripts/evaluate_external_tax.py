"""Measure corpus coverage and fallback behavior on RAG Eval PT-BR."""
import argparse
from collections import Counter
import json
from pathlib import Path

from app import INDEX, research
from scripts.prepare_lora import write_json


def run(golden):
    available = {f"ctn:art-{article.lower()}"
                 for source in INDEX.passages.values() if source.get("law") == "ctn"
                 for article in source["articles"]}
    rows = []
    for entry in golden["rows"]:
        case = entry["row"]
        required = set(case["golden_passage_ids"])
        actual = research(case["question"])
        cited = {key for claim in actual["claims"] for key in claim["citations"]}
        rows.append({
            "id": case["id"], "upstream_answerable": case["answerable"], "required_articles": sorted(required),
            "articles_in_lastro": sorted(available & required),
            "all_articles_indexed": bool(required) and required <= available,
            "status": actual["status"], "cited": sorted(cited),
        })
    return {
        "source": "rafaelsouza-tech/rag-eval-ptbr/tributario-golden/test",
        "rows_scored": len(rows),
        "all_articles_indexed": sum(row["all_articles_indexed"] for row in rows),
        "any_article_indexed": sum(bool(row["articles_in_lastro"]) for row in rows),
        "response_status": dict(Counter(row["status"] for row in rows)),
        "note": "Cobertura por dispositivo e comportamento da rota. A avaliação não atribui correção jurídica.",
        "cases": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("golden", type=Path)
    parser.add_argument("--out", type=Path, default=Path("runs/external-tax.json"))
    opts = parser.parse_args()
    write_json(opts.out, run(json.loads(opts.golden.read_text())))
