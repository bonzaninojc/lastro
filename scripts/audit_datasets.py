"""Audit pinned external data against the accepted experiment examples."""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

from app import INDEX, normalize, tokens
from scripts.ingest import read
from scripts.prepare_lora import write_json

STEM = re.compile(r"reincid|dosimetr|depurador", re.I)
REVIEWS = {
    70367: "O art. 63 sustenta a exigência de trânsito em julgado antes do novo crime.",
    70383: "A resposta usa 'inferior a cinco anos'. O inciso exclui a condenação quando o período for superior a cinco anos.",
    70390: "O inciso trata do efeito reincidencial. As conclusões sobre primariedade e benefícios exigem outras fontes.",
}


def message(row, role):
    return next((item["content"] for item in row["messages"] if item["role"] == role), "")


def audit_sft(path):
    count = Counter()
    reviews = []
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            row = json.loads(line)
            count["total"] += 1
            metadata = row["metadata"]
            if normalize(metadata.get("area", "")) != "penal":
                continue
            count["criminal"] += 1
            if not (STEM.search(message(row, "user")) and metadata.get("texto_original")
                    and metadata.get("formato_treino") == "contextual_com_texto_base"):
                continue
            count["candidates"] += 1
            count["group_" + metadata["dataset"]] += 1
            if number in REVIEWS:
                reviews.append({"line": number, "article": metadata["artigo_origem"],
                                "source": metadata["fonte"], "review": REVIEWS[number],
                                "eligible": False})
    return {"counts": dict(count), "accepted": 0, "sample_of_manual_reviews": reviews,
            "exclusion": "O diploma Decreto-Lei 2.848/1940 está integralmente reservado ao teste."}


def audit_benchmark(path, experiment):
    selection = read("benchmark_selection.json")
    rows = {str(row["id"]): row for row in json.loads(path.read_text(encoding="utf-8"))}
    ids = set(selection["scored"]) | set(selection["reserved_unscored"])
    if not ids <= rows.keys():
        raise ValueError("IDs reservados ausentes na revisão do benchmark")
    training = [" ".join(tokens(row["question"])) for row in experiment["train"]]
    train_groups = {INDEX.passages[key]["group"] for row in experiment["train"] for key in row["sources"]}
    train_processes = {re.sub(r"\D", "", group) for group in train_groups}
    detailed = []
    for key in sorted(ids, key=int):
        item = rows[key]
        question = message(item, "user")
        signature = " ".join(tokens(question))
        surfaces = set(re.sub(r"\D", "", part) for part in re.findall(r"\b\d[\d.]{4,}\d\b", question))
        best = max(
            len(set(signature.split()) & set(other.split())) / max(1, len(set(signature.split()) | set(other.split())))
            for other in training
        )
        expected = selection["scored"].get(key)
        relevant = set(expected["sources"]) if expected else set()
        retrieved = [source["id"] for source in INDEX.search(question, {}, limit=5)]
        process_overlap = sorted(surfaces & train_processes)
        doc_overlap = bool({INDEX.passages[id]["group"] for id in relevant} & train_groups)
        detailed.append({
            "id": key, "type": item["type"], "reference": item["answer"],
            "note": expected["reason"] if expected else selection["reserved_unscored"][key],
            "exact_question_overlap": signature in training, "max_token_jaccard_to_train": round(best, 4),
            "process_overlap": process_overlap, "document_overlap_scored_item": doc_overlap if expected else None,
            "relevant": sorted(relevant), "recall_at_5": len(relevant.intersection(retrieved)) / len(relevant) if relevant else None,
        })
    return detailed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sft", type=Path)
    parser.add_argument("bench", type=Path)
    parser.add_argument("--out", type=Path, default=Path("runs/dataset-audit.json"))
    args = parser.parse_args()
    report = {"legal_br_sft": audit_sft(args.sft),
              "legalbench_br": audit_benchmark(args.bench, read("experiment.json"))}
    write_json(args.out, report)
    print(report["legal_br_sft"]["counts"])


if __name__ == "__main__":
    main()
