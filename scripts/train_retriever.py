"""Train on SFT question→article labels with corroborated official text.

SFT answer strings are deliberately unused. Training examples and fingerprints stay local.
"""
import argparse
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from retriever import LearnedRetriever, folded, query_features
from scripts.ingest import ROOT, read

HELD_ARTICLES = {"1", "18", "20", "25", "59", "61", "63", "64", "65", "67", "68", "120", "121",
                 "129", "138", "147", "155", "157", "163", "171", "180", "288", "312", "331"}
ART = re.compile(r"^Art\.\s*(\d+)[º°]?(?:-([a-z]))?", re.I)


def normalized(value):
    return " ".join(re.findall(r"[a-z0-9]+", folded(value)))


def confirmed(caput, source_text):
    caput = ART.sub("", caput, count=1)
    caput = re.sub(r"\([^)]*\)$", "", caput.strip())
    # A normalized literal span is checked against the official caput, rather than trusting the model's label alone.
    wording = normalized(caput).split()
    return len(wording) >= 8 and " ".join(wording[:min(14, len(wording))]) in normalized(source_text)


def collect(path):
    source = {row["articles"][0]: row["segments"][0]["quote"].splitlines()[0]
              for row in read("codigo-penal.json") if row["articles"][0] not in HELD_ARTICLES}
    grouped = defaultdict(list)
    fingerprints = set()
    audited = Counter()
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            meta = row["metadata"]
            if meta.get("dataset") != "CP" or meta.get("formato_treino") != "contextual_com_texto_base":
                continue
            audited["penal_with_base_text"] += 1
            label = ART.match(meta.get("artigo_origem", ""))
            if not label:
                continue
            article = f"{label[1]}-{label[2].upper()}" if label[2] else label[1]
            if article not in source or not confirmed(source[article], meta.get("texto_original") or ""):
                continue
            question = next((entry["content"] for entry in row["messages"] if entry["role"] == "user"), "")
            features = query_features(question)
            if not 3 <= len(features) <= 120:
                continue
            fingerprint = hashlib.sha256(" ".join(sorted(features)).encode()).hexdigest()
            if fingerprint in fingerprints:
                audited["duplicates_removed"] += 1
                continue
            fingerprints.add(fingerprint)
            grouped[article].append((fingerprint, question, features))
    return grouped, audited


def train(grouped):
    train_rows = {}
    evaluation = []
    frequency = Counter()
    for article, rows in sorted(grouped.items()):
        if len(rows) < 3:
            continue
        rows = sorted(rows)[:22]
        evaluation.extend((article, item[1]) for item in rows[::5])
        filtered = [features for index, (_, _, features) in enumerate(rows) if index % 5]
        words = Counter(feature for features in filtered for feature in features)
        frequency.update(words.keys())
        train_rows[article] = (len(filtered), words)
    size = len(train_rows)
    idf = {word: math.log1p((size - count) / (count + 1)) for word, count in frequency.items()}
    features = defaultdict(list)
    for article, (_, words) in train_rows.items():
        weights = {word: (1 + math.log(value)) * idf[word] for word, value in words.items()}
        norm = math.hypot(*weights.values())
        for word, weight in weights.items():
            features[word].append([article, round(weight / norm, 6)])
    return {"family": "supervised-tfidf-centroids", "source_revision": "d29092874619fed72c2561ff875189d33624d88b",
            "features": {word: [round(idf[word], 6), pairs] for word, pairs in sorted(features.items())}}, train_rows, evaluation


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("dataset", type=Path)
    args = cli.parse_args()
    grouped, audited = collect(args.dataset)
    model, train_rows, test = train(grouped)
    assert len(train_rows) >= 30 and test
    predictor = LearnedRetriever(model)
    ranks = []
    for article, question in test:
        ranked = list(predictor.rank(question))
        ranks.append(ranked.index(article) + 1 if article in ranked else 100)
    report = {**audited, "articles": len(train_rows), "training_questions": sum(count for count, _ in train_rows.values()),
              "held_queries_seen_articles": len(test), "recall_at_1": sum(rank == 1 for rank in ranks) / len(test),
              "recall_at_5": sum(rank <= 5 for rank in ranks) / len(test), "held_articles": sorted(HELD_ARTICLES)}
    for path, data in [(ROOT / "data/legal-retriever.json", model), (ROOT / "docs/results/retriever-v3.json", report)]:
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
