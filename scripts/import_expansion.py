"""Build selected, attributable excerpts from Câmara snapshots."""
import hashlib
import json
from pathlib import Path
import re

from scripts.import_code import ARTICLE_START, Paragraphs
from scripts.ingest import ROOT

SPECS = {
    "ctn": ("Código Tributário Nacional", "lei-5172-1966", "direito-tributario",
            "lei/1960-1969/lei-5172-25-outubro-1966-358971-normaatualizada-pl.html", {
                "113": ("Obrigação tributária principal e acessória", [0, 1, 2, 3]),
                "142": ("Lançamento tributário", [0]),
            }),
    "lep": ("Lei de Execução Penal", "lei-7210-1984", "execucao-penal",
            "lei/1980-1987/lei-7210-11-julho-1984-356938-normaatualizada-pl.html", {
                "66": ("Competência do juízo da execução", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]),
                "112": ("Progressão de regime", [0, 16, 17]),
                "126": ("Remição por estudo ou trabalho", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]),
                "127": ("Falta grave e tempo remido", [0]),
                "128": ("Contagem do tempo remido", [0]),
                "131": ("Livramento condicional", [0]),
                "132": ("Condições do livramento condicional", [0]),
                "197": ("Agravo em execução", [0]),
            }),
    "cpp": ("Código de Processo Penal", "decreto-lei-3689", "processo-penal",
            "declei/1940-1949/decreto-lei-3689-3-outubro-1941-322206-normaatualizada-pe.html", {
                "155": ("Prova produzida em contraditório", [0, 1]),
                "157": ("Provas ilícitas", [0, 1, 2, 3]),
                "282": ("Medidas cautelares", [0, 1, 2]),
                "312": ("Prisão preventiva", [0, 1, 2]),
                "315": ("Fundamentação da prisão preventiva", [0, 1]),
                "316": ("Revogação e revisão da prisão preventiva", [0, 1]),
                "593": ("Apelação criminal", [0, 1, 2, 3]),
            }),
}
DATE = "2026-11-29"
ANNOTATION = re.compile(r'\s*\((?:“Caput”|Parágrafo único transformado|Primitivo)[^\n]*\)$')


def load_articles(snapshot, requested):
    parser = Paragraphs()
    parser.feed(snapshot)
    articles = {}
    for start, line in enumerate(parser.rows):
        match = ARTICLE_START.match(line)
        if match and match[1] in requested and match[1] not in articles:
            block = [line]
            for following in parser.rows[start + 1:]:
                if not re.match(r"^(?:§|[IVXLCDM]+\s*[-–—]|[a-z]\)|Parágrafo único)", following):
                    break
                block.append(following)
            articles[match[1]] = block
    return articles


def main():
    rows = []
    for law, (title, group, topic, endpoint, selection) in SPECS.items():
        snapshot = (ROOT / "runs/legislacao" / ("ctn-camara.html" if law == "ctn" else f"{law}.html")).read_bytes()
        url = "https://www2.camara.leg.br/legin/fed/" + endpoint
        provenance = f"camara-{law}"
        articles = load_articles(snapshot.decode(), selection)
        for article, (subtitle, positions) in selection.items():
            paragraphs = articles[article]
            segments = []
            for i in positions:
                quote = ANNOTATION.sub("", paragraphs[i])
                locator = f"Art. {article}, caput" if i == 0 else f"Art. {article} · {quote.split('.')[0].split(' - ')[0].split('º')[0]}".rstrip() + ("º" if quote.startswith("§") else "")
                segments.append({"id": f"{law}-{article}-{i}", "quote": quote, "locator": locator})
            rows.append({
                "doc_id": f"{law}-{article}", "group": group, "law": law, "title": title,
                "subtitle": subtitle, "topic": topic, "tribunal": "Federal", "body": "Câmara dos Deputados",
                "kind": "legislacao", "date": DATE, "date_label": "Consulta à fonte", "url": url,
                "articles": [article], "provenance": provenance, "segments": segments,
            })
        print(law, hashlib.sha256(snapshot).hexdigest())
    (ROOT / "data/expansion.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
