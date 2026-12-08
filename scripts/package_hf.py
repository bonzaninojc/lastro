"""Package separate local uploads for the Hugging Face dataset and Docker Space."""
import argparse
import json
from pathlib import Path
from shutil import copy2, copytree

from scripts.ingest import ROOT, read


def package(out, bench):
    project = ROOT
    dataset = out / "dataset"
    demo = out / "space"
    (dataset / "data").mkdir(parents=True, exist_ok=True)
    demo.mkdir(parents=True, exist_ok=True)
    index = read("index.json")
    keys = set()
    for split in ("train", "valid", "test"):
        filename = f"benchmark-{split}.jsonl"
        path = bench / filename
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                entry = json.loads(line)
                keys.update(entry["sources"])
                keys.add(entry["target_source"])
        copy2(path, dataset / "data" / filename)
    with (dataset / "sources.jsonl").open("w", encoding="utf-8") as stream:
        for key in sorted(keys):
            stream.write(json.dumps(index[key], ensure_ascii=False) + "\n")
    copy2(bench / "audit.json", dataset)
    copy2(project / "data/manifest.json", dataset)
    copy2(project / "docs/huggingface/dataset-card.md", dataset / "README.md")
    copy2(project / "docs/huggingface/space-card.md", demo / "README.md")
    for filename in ("app.py", "retriever.py"):
        copy2(project / filename, demo)
    (demo / "scripts").mkdir(exist_ok=True)
    copy2(project / "scripts/ingest.py", demo / "scripts")
    copytree(project / "web", demo / "web", dirs_exist_ok=True)
    (demo / "data").mkdir(exist_ok=True)
    for filename in ("index.json", "cases.json", "expansion-cases.json", "legal-retriever.json", "manifest.json"):
        copy2(project / "data" / filename, demo / "data")
    comparison = project / "docs/results/dense-v4.json"
    if comparison.exists():
        (demo / "docs/results").mkdir(parents=True, exist_ok=True)
        copy2(comparison, demo / "docs/results")
    (demo / "Dockerfile").write_text(
        "FROM python:3.14-slim\n"
        "RUN useradd -m -u 1000 user\n"
        "WORKDIR /app\n"
        "COPY --chown=user:user . /app/\n"
        "USER user\n"
        "ENV LASTRO_DEMO_ONLY=1 PYTHONUNBUFFERED=1\n"
        "EXPOSE 7860\n"
        'CMD ["python", "app.py", "--host", "0.0.0.0", "--port", "7860"]\n'
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("runs/huggingface"))
    parser.add_argument("--bench", type=Path, default=Path("runs/lastro-bench"))
    args = parser.parse_args()
    package(args.out, args.bench)
