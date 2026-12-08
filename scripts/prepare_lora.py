"""Freeze the exact context, create MLX chat JSONL and check split leakage."""
import json
from collections import defaultdict
from hashlib import sha256
from itertools import combinations

from app import EXPERIMENT_SYSTEM, INDEX, model_input, normalize, reference_output, tokens, validated
from scripts.ingest import ROOT, read


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def duplicate_check(splits):
    groups = defaultdict(set)
    fingerprints = defaultdict(set)
    questions = {}
    for split, rows in splits.items():
        for row in rows:
            signature = set(tokens(row["question"]))
            key = " ".join(tokens(row["question"]))
            if key in questions:
                raise ValueError(f"Pergunta duplicada: {row['id']}")
            questions[key] = (split, row["id"], signature)
            for source in row["context"]:
                groups[split].add(source["group"])
                fingerprints[split].add(sha256(normalize(source["quote"]).encode()).hexdigest())
    near = []
    for (left, a, terms_a), (right, b, terms_b) in combinations(questions.values(), 2):
        if left != right and terms_a and terms_b and len(terms_a & terms_b) / len(terms_a | terms_b) >= 0.75:
            near.append([a, b])
    for left, right in combinations(splits, 2):
        if groups[left] & groups[right] or fingerprints[left] & fingerprints[right]:
            raise ValueError(f"Sobreposição documental entre {left} e {right}")
    return {"groups": {key: sorted(values) for key, values in groups.items()},
            "cross_split_question_jaccard_ge_0_75": near, "exact_cross_split_quotes": 0}


def prepare():
    splits = read("experiment.json")
    output = ROOT / "runs" / "training"
    for rows in splits.values():
        for row in rows:
            context = [INDEX.passages[key] for key in row["sources"]]
            response = reference_output(row["claims"], row["missing"], context)
            if validated(response, context)[1]:
                raise ValueError(row["id"])
            row["context"] = context
            row["messages"] = [
                {"role": "system", "content": EXPERIMENT_SYSTEM},
                {"role": "user", "content": model_input(row["question"], context)},
                {"role": "assistant", "content": json.dumps(response, ensure_ascii=False)},
            ]
    audit = duplicate_check(splits)
    write_json(output / "split-audit.json", audit)
    write_json(output / "frozen.json", splits)
    for split, rows in splits.items():
        lines = [json.dumps({"messages": row["messages"]}, ensure_ascii=False) for row in rows]
        (output / f"{split}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print({split: len(rows) for split, rows in splits.items()}, audit)


if __name__ == "__main__":
    prepare()
