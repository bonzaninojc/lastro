"""Check matching ementa and inteiro teor before using a STJ-SumBR record."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from app import INDEX, normalize
from scripts.prepare_lora import write_json

HEADINGS = re.compile(r"(?m)^\s*(ACÓRDÃO|EMENTA|RELATÓRIO|VOTO|DISPOSITIVO)\s*$")
WORD = re.compile(r"[a-z0-9]+")


def tokens(value):
    return Counter(WORD.findall(normalize(value)))


def audit(sample):
    local_processes = {re.sub(r"\D", "", source.get("process", "")) for source in INDEX.passages.values()}
    rows = []
    for item in sample["rows"]:
        row = item["row"]
        if row["area_direito"] != "penal":
            continue
        document = row["documento"] or ""
        spans = list(HEADINGS.finditer(document))
        embedded = [document[marker.end():spans[i + 1].start() if i + 1 < len(spans) else len(document)]
                    for i, marker in enumerate(spans) if marker[1] == "EMENTA"]
        source = tokens(row["ementa"] or "")
        similarity = max((sum((source & tokens(section)).values()) / sum((source | tokens(section)).values())
                          for section in embedded if source and section.strip()), default=None)
        not_truncated = not {"ementa", "documento"} & set(item.get("truncated_cells", []))
        matched = similarity is not None and similarity >= .80 and not_truncated
        rows.append({
            "process": row["id"], "registration": row["numero_registro"], "document_sequence": row["seq_documento"],
            "source_trial_date": row["data_julgamento"], "source_publication_date": row["data_publicacao"],
            "sections": [marker[1] for marker in spans], "ementa_overlap": round(similarity, 4) if similarity is not None else None,
            "already_indexed": row["numero_registro"] in local_processes, "candidate_for_official_review": matched,
        })
    return {"dataset": sample["dataset"], "config": sample["config"], "split": sample["split"],
            "sample_size": len(sample["rows"]), "criminal": len(rows), "candidates": sum(r["candidate_for_official_review"] for r in rows),
            "method": "Sobreposição lexical entre ementa externa e seção EMENTA do inteiro teor; revisão oficial posterior.",
            "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sample", type=Path)
    parser.add_argument("--out", type=Path, default=Path("runs/stj-sumbr-audit.json"))
    options = parser.parse_args()
    write_json(options.out, audit(json.loads(options.sample.read_text())))
