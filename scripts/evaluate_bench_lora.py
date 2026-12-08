"""Compare Qwen and LoRA on the same reproducible subset of Lastro Bench."""
import argparse
from collections import Counter
from itertools import zip_longest
import json
from pathlib import Path
from random import Random

from app import INDEX, normalize
from scripts.compare_lora import run
from scripts.prepare_lora import write_json


def load_examples(folder):
    with (folder / "benchmark-test.jsonl").open() as cases, (folder / "test.jsonl").open() as prompts:
        for case, prompt in zip_longest(cases, prompts):
            if case is None or prompt is None:
                raise ValueError("Perguntas e prompts desalinhados")
            item = json.loads(case)
            messages = json.loads(prompt)["messages"]
            text = json.loads(messages[1]["content"])["question"]
            if item["question"] != text:
                raise ValueError("Perguntas e prompts desalinhados")
            yield {**item, "messages": messages,
                   "context": [INDEX.passages[key] for key in item["sources"]]}


def select(examples, per_family):
    Random(17).shuffle(examples)
    selected = []
    topics = set()
    counts = Counter()
    for row in examples:
        family = row["family"]
        document = row["target_document"]
        if counts[family] < per_family and document not in topics:
            selected.append(row)
            topics.add(document)
            counts[family] += 1
    return selected


def score(result):
    reference_matched = 0
    supported_extractive = 0
    source_matched = 0
    for row in result["examples"]:
        expected = {key for claim in row["reference"] for key in claim["citations"]}
        cited = {key for claim in row["claims_verified"] for key in claim["citations"]}
        exact = {normalize(claim["text"]).strip() for claim in row["reference"]}
        generated = {normalize(claim["text"]).strip() for claim in row["claims_verified"]}
        if expected and expected <= cited:
            source_matched += 1
            if exact <= generated:
                reference_matched += 1
        supported_extractive += sum(
            any(normalize(claim["text"]).strip() in normalize(INDEX.passages[key]["quote"])
                for key in claim["citations"])
            for claim in row["claims_verified"]
        )
    return {**result, "correct_expected_source": source_matched,
            "exact_reference_and_source": reference_matched, "literal_claims_inside_citations": supported_extractive}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("runs/lastro-bench"))
    parser.add_argument("--adapter", default="runs/adapter-bench")
    parser.add_argument("--model", default="runs/qwen-1.5b")
    parser.add_argument("--per-family", type=int, default=4)
    parser.add_argument("--out", type=Path, default=Path("runs/lora-bench-comparison.json"))
    args = parser.parse_args()
    examples = select(list(load_examples(args.data)), args.per_family)
    base = score(run(args.model, None, examples, short_ids=True))
    lora = score(run(args.model, args.adapter, examples, short_ids=True))
    assert [row["prompt_sha256"] for row in base["examples"]] == [row["prompt_sha256"] for row in lora["examples"]]
    write_json(args.out, {"families": dict(Counter(row["family"] for row in examples)), "base": base, "lora": lora})


if __name__ == "__main__":
    main()
