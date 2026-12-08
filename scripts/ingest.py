"""Build a deterministic, offset-addressed snapshot from curated excerpts."""
import hashlib
import json
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def build(rows):
    passages = {}
    for row in rows:
        metadata = {key: value for key, value in row.items() if key != "segments"}
        url = urlparse(row["url"])
        if url.scheme != "https" or url.hostname not in {
            "www.planalto.gov.br", "scon.stj.jus.br", "processo.stj.jus.br",
            "www.stj.jus.br", "legis.senado.leg.br", "www2.camara.leg.br"
        }:
            raise ValueError(f"URL oficial inválida: {row['url']}")
        date.fromisoformat(row["date"])
        if row["tribunal"] == "STJ" and not (row.get("process") and row.get("body")):
            raise ValueError("Julgado sem processo ou órgão")
        snapshot = "\n\n".join(segment["quote"] for segment in row["segments"])
        digest = hashlib.sha256(snapshot.encode()).hexdigest()
        offset = 0
        for segment in row["segments"]:
            end = offset + len(segment["quote"])
            if segment["id"] in passages or not segment["quote"].strip():
                raise ValueError(f"Trecho inválido ou repetido: {segment['id']}")
            passages[segment["id"]] = {
                **metadata, **segment, "snapshot": snapshot, "sha256": digest,
                "start": offset, "end": end,
            }
            offset = end + 2
    return passages


if __name__ == "__main__":
    passages = build(read("sources.json") + read("codigo-penal.json") + read("legislacao-especial.json")
                     + read("expansion.json") + read("partilha-divorcio.json"))
    path = ROOT / "data" / "index.json"
    path.write_text(json.dumps(passages, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(passages)} trechos indexados")
