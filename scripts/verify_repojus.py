"""Verify the selected passage against the pinned upstream Parquet shard."""
import argparse
import re
from hashlib import file_digest
from pathlib import Path

import duckdb

from scripts.ingest import read


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("shard", type=Path)
    args = parser.parse_args()
    selected = [row for row in read("sources.json") if row["provenance"] == "repojus"]
    manifest = next(row for row in read("manifest.json")["sources"] if row["id"] == "repojus")
    with args.shard.open("rb") as handle:
        assert file_digest(handle, "sha256").hexdigest() == manifest["shard_sha256"]
    with duckdb.connect() as database:
        for row in selected:
            source = database.execute("""
                SELECT processo, tribunal, texto_sha256, url, texto_integral, tipo_decisao
                FROM read_parquet(?) WHERE doc_id = ?
            """, [str(args.shard), row["repojus_id"]]).fetchone()
            process, tribunal, digest, url, full_text, kind = source
            assert (process, tribunal, digest, url, kind) == (
                row["repojus_origin_process"], row["tribunal"], row["repojus_text_sha256"], row["url"], "acordao"
            )
            ementa = full_text.split("EMENTA", 1)[1].split("ACÓRDÃO", 1)[0]
            ementa = re.sub(r"(?<=\w)-\n(?=\w)", "-", ementa)
            assert all(segment["quote"] in " ".join(ementa.split()) for segment in row["segments"])
            print("Ementa e proveniência conferidas:", row["process"])


if __name__ == "__main__":
    main()
