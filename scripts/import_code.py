"""Produce article excerpts from the Câmara's official consolidated Penal Code."""
import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path

from scripts.ingest import ROOT, read

CAMARA_URL = ("https://www2.camara.leg.br/legin/fed/declei/1940-1949/"
              "decreto-lei-2848-7-dezembro-1940-412868-normaatualizada-pe.html")
ARTICLE_START = re.compile(r"^Art\.\s*(\d+(?:-[A-Z]+)?)(?:[.º°]|\s|$)\s*", re.I)
ANNOTATION = re.compile(r"\s*\((?:(?:[A-Za-zÀ-ÿ]+\s+){0,4})?(?:redação dada|acrescid[oa]|revogad[oa]|vide|vetad[oa]|incluíd[oa])\b[^()]*\)", re.I)
HEADING = re.compile(r"^(?:TÍTULO|CAPÍTULO|SEÇÃO|SUBSEÇÃO|PELA ORDEM|LIVRO|PARTE)\b", re.I)


class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.current = None
        self.hidden = []
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag == "p":
            self.current = []
        if tag in {"strike", "s", "del", "script", "style"} or (
            tag == "span" and "line-through" in dict(attrs).get("style", "").lower()
        ):
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()
        if tag == "p" and self.current is not None:
            content = " ".join("".join(self.current).split())
            clean = " ".join(ANNOTATION.sub("", content).split())
            if clean:
                self.rows.append(clean)
            self.current = None

    def handle_data(self, data):
        if self.current is not None and not self.hidden:
            self.current.append(data)


def extract_articles(html):
    parser = Paragraphs()
    parser.feed(html)
    articles = {}
    number = None
    rubric = ""
    for paragraph in parser.rows:
        article = ARTICLE_START.match(paragraph)
        if article:
            number = article[1].upper()
            if number in articles:
                raise ValueError(f"Artigo duplicado no texto oficial: {number}")
            articles[number] = (rubric or f"Código Penal · art. {number}", [paragraph])
            rubric = ""
        elif HEADING.match(paragraph) or paragraph.startswith(("Rio de Janeiro,", "Brasília,", "Este texto")):
            number = None
            rubric = ""
        elif (
            1 <= len(paragraph.split()) <= 10 and re.match(r"^[A-ZÀ-Þ][^.:;()]*$", paragraph)
            and not re.match(r"^(?:Parágrafo|Pena|I[VXLCDM]*\b)", paragraph)
        ):
            rubric = paragraph
        elif number:
            articles[number][1].append(paragraph)
    return articles


def rows_from(html, snapshot):
    curated = {
        article for row in read("sources.json")
        if row["group"] == "decreto-lei-2848" for article in row["articles"]
    }
    rows = []
    for number, (title, paragraphs) in extract_articles(html).items():
        if number in curated or len(paragraphs[0]) <= len(f"Art. {number}."):
            continue
        combined = "\n".join(paragraphs)
        if re.fullmatch(r"Art\.\s*[\w-]+[.º°]?\s*(?:\(Revogado\)|\(Vetado\))?\s*", combined, re.I):
            continue
        segments = []
        # Keep the caput and its immediate sanction in the same passage when present.
        chunk = []
        for paragraph in paragraphs:
            if chunk and sum(map(len, chunk)) + len(paragraph) > 1250:
                segments.append(chunk)
                chunk = []
            chunk.append(paragraph)
        if chunk:
            segments.append(chunk)
        rows.append({
            "doc_id": f"cp-article-{number.lower()}", "group": "decreto-lei-2848",
            "law": "cp", "title": "Código Penal", "subtitle": title, "tribunal": "Federal",
            "body": "Câmara dos Deputados", "kind": "legislacao", "topic": "codigo-penal",
            "date": snapshot, "date_label": "Versão da fonte", "url": CAMARA_URL,
            "articles": [number], "provenance": "camara-cp",
            "segments": [
                {"id": f"cp-art-{number.lower()}-{index}", "locator": f"Art. {number}" + (f" · trecho {index}" if len(segments) > 1 else ""),
                 "quote": "\n".join(segment)}
                for index, segment in enumerate(segments, 1)
            ],
        })
    if len(rows) < 270 or not any(row["articles"] == ["171"] for row in rows):
        raise ValueError("Extração incompleta do Código Penal")
    return rows


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("html", type=Path)
    cli.add_argument("--snapshot", required=True)
    args = cli.parse_args()
    rows = rows_from(args.html.read_text(encoding="utf-8"), args.snapshot)
    path = ROOT / "data" / "codigo-penal.json"
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(rows)} artigos da Câmara extraídos")


if __name__ == "__main__":
    main()
