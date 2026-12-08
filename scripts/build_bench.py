"""Generate a reproducible, source-grounded synthetic benchmark and MLX splits."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from random import Random
import re

from app import LIVE_SYSTEM, model_input, normalize
from scripts.ingest import read
from scripts.prepare_lora import write_json

SEED = 20261129
TOTALS = {"train": 16000, "valid": 2000, "test": 2000}
DIRECTIVE = LIVE_SYSTEM + (
    ' Formato JSON: {"claims":[{"text":"afirmação","source_ids":["1"]}],"missing":""}.'
    " Se a pergunta pedir o texto, cite literalmente a parte solicitada."
)
ARTICLE = [
    "O que diz {target}?",
    "Pode mostrar o texto de {target}?",
    "Quero conferir a redação de {target}.",
    "Qual é a regra apresentada em {target}?",
    "O que está escrito em {target}?",
    "Me mostra o começo de {target}?",
    "Pode localizar {target}?",
    "Qual é o trecho inicial de {target}?",
    "Preciso consultar {target}.",
    "Transcreva o início de {target}.",
    "Me ajuda a localizar {target}.",
    "O que a lei diz em {target}?",
    "Onde encontro o texto de {target}?",
    "Mostre o enunciado inicial de {target}.",
]
PLAIN = [
    "Qual trecho da lei trata de {topic}?",
    "Onde vejo a regra sobre {topic}?",
    "Como a lei aborda {topic}?",
    "Tem um dispositivo sobre {topic}?",
    "O que a lei prevê sobre {topic}?",
    "Onde está prevista a regra de {topic}?",
    "Qual passagem serve de referência sobre {topic}?",
    "Estou pesquisando {topic}. Qual é o dispositivo?",
]
MISSING = [
    "Esse texto mostra que o réu do caso fictício de {target} confessou?",
    "Em que data ocorreu o fato do caso fictício relativo a {target}?",
    "Qual foi a pena concreta no caso fictício sobre {target}?",
    "O recurso do caso fictício relacionado a {target} foi provido?",
    "Qual foi a data do julgamento no caso fictício sobre {target}?",
    "Nesse caso fictício de {target}, há prova de reincidência?",
    "Quais provas foram juntadas no caso fictício referente a {target}?",
    "Quem julgou o caso fictício relacionado a {target}?",
]
OPENERS = ("", "Para uma pesquisa jurídica, ", "Estou revisando uma hipótese fictícia. ", "Para conferir a fonte, ", "")
ENDINGS = ("", " Cite a fonte.", " Seja breve.", " Quero só o trecho pertinente.", " Responda usando o material recebido.", "")
LEXEMES = re.compile(r"[a-z0-9]+")


def group_key(source):
    process = source.get("process")
    if process:
        return f"processo:{source['tribunal']}:{re.sub(r'[^a-z0-9]', '', normalize(process))}"
    # Each provision is an indexed document. Merge versions and curated excerpts of that provision.
    articles = source.get("articles")
    if source["kind"] == "legislacao" and len(articles) == 1:
        return f"{source['group']}:{articles[0]}"
    return source["doc_id"]


def prefix(text, opener, ending):
    return opener + (text[0].lower() + text[1:] if opener.endswith(", ") else text) + ending


def examples_for(groups, split, size, rng, unique_topics):
    seen = set()
    keys = sorted(groups)
    for key in keys:
        groups[key].sort(key=lambda row: (row["start"] != 0, row["id"]))
    available = [key for key in keys if groups[key][0]["kind"] == "legislacao"]
    decks = {}
    for key in available:
        source = groups[key][0]
        topic = source["subtitle"].lower()
        variants = [(q, "artigo") for q in ARTICLE]
        if normalize(topic) in unique_topics and "· art." not in topic:
            variants.extend((q, "tema") for q in PLAIN)
        variants.extend((q, "fato_ausente") for q in MISSING)
        variants.extend([
            ("Mostre o trecho de {target} usando as fontes fornecidas.", "fonte_parecida"),
            ("Encontrei outra norma. O material contém {target}?", "fonte_parecida"),
            ("Consegue citar a redação de {target} com o que recebeu?", "fonte_parecida"),
            ("A fonte recebida é suficiente para localizar {target}?", "fonte_parecida"),
            ("Que dispositivo sustenta uma resposta sobre {topic}?", "fonte_parecida"),
        ])
        deck = [(template, family, op, end) for template, family in variants
                for op in dict.fromkeys(OPENERS) for end in dict.fromkeys(ENDINGS)
                if "{topic}" not in template or (normalize(topic) in unique_topics and "· art." not in topic)]
        rng.shuffle(deck)
        decks[key] = deck

    rows = []
    while len(rows) < size:
        rng.shuffle(available)
        previous_count = len(rows)
        for key in available:
            source = groups[key][0]
            target = f"art. {source['articles'][0]} de {source['title']}"
            target = target.replace("de Código", "do Código").replace("de Lei", "da Lei")
            topic = source["subtitle"].lower()
            while decks[key]:
                template, family, opener, ending = decks[key].pop()
                question = prefix(template.format(target=target, topic=topic), opener, ending)
                plain = tuple(LEXEMES.findall(normalize(question)))
                if plain not in seen:
                    seen.add(plain)
                    break
            else:
                continue

            def similarity(other):
                terms = set(LEXEMES.findall(normalize(other["subtitle"])))
                target_terms = set(LEXEMES.findall(normalize(topic)))
                return (other["articles"] == source["articles"],
                        len(terms & target_terms), other["group"] == source["group"])

            negatives = [groups[k][0] for k in keys if k != key and
                         groups[k][0]["sha256"] != source["sha256"] and
                         groups[k][0]["subtitle"] != source["subtitle"]]
            # Sample before ranking so documents with similar headings do not dominate all contexts.
            other = max(rng.sample(negatives, min(len(negatives), 9)), key=similarity)
            if family == "fonte_parecida":
                context = [other]
            else:
                context = [source, other] if rng.random() < .70 else [source]
            rng.shuffle(context)
            positive = family in {"artigo", "tema"}
            if family == "fato_ausente":
                missing = "Faltam os autos ou a decisão do caso hipotético para verificar o fato perguntado."
            elif family == "fonte_parecida":
                missing = f"Falta o trecho de {target} entre os trechos fornecidos."
            else:
                missing = ""
            claims = [{"text": source["quote"].splitlines()[0], "citations": [source["id"]]}] if positive else []
            rows.append({
                "id": f"{split}-{len(rows) + 1:05d}", "question": question, "family": family,
                "expected": "answered" if positive else "insufficient", "synthetic": True,
                "target_document": key, "target_source": source["id"],
                "sources": [row["id"] for row in context], "claims": claims, "missing": missing,
            })
            if len(rows) == size:
                return rows
        if len(rows) == previous_count:
            raise ValueError(f"Variações únicas insuficientes para {split}")
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("runs/lastro-bench"))
    args = parser.parse_args()
    # The CTN extension is reserved for external tributary regression.
    passages = {key: source for key, source in read("index.json").items()
                if source.get("law") != "ctn"}
    grouped = defaultdict(list)
    for source in passages.values():
        if 45 <= len(source["quote"]) <= 1800 and not source.get("valid_until"):
            grouped[group_key(source)].append(source)
    # Identical literal passages always travel with the same document component.
    by_digest = {}
    owners = {}
    for key, values in sorted(grouped.items()):
        owners[key] = key
        for source in values:
            digest = hashlib.sha256(normalize(source["quote"]).encode()).hexdigest()
            if digest in by_digest:
                a, b = key, by_digest[digest]
                while owners[a] != a:
                    a = owners[a]
                while owners[b] != b:
                    b = owners[b]
                owners[a] = b
            by_digest[digest] = key

    rng = Random(SEED)
    components = sorted(key for key in owners if owners[key] == key)
    rng.shuffle(components)
    valid_end = len(components) * 2 // 10
    test_end = len(components) // 10
    assignment = {key: "test" if i < test_end else "valid" if i < valid_end else "train"
                  for i, key in enumerate(components)}
    buckets = {name: {} for name in TOTALS}
    for key, values in grouped.items():
        owner = key
        while owners[owner] != owner:
            owner = owners[owner]
        buckets[assignment[owner]][key] = values

    args.out.mkdir(parents=True, exist_ok=True)
    report = {"seed": SEED, "synthetic": True, "total": sum(TOTALS.values()), "splits": {},
              "index_sha256": hashlib.sha256(json.dumps(passages, ensure_ascii=False, sort_keys=True).encode()).hexdigest()}
    topics = Counter(normalize(source["subtitle"]) for values in grouped.values()
                     for source in {row["subtitle"]: row for row in values}.values())
    unique_topics = {topic for topic, count in topics.items() if count == 1}
    seen, used_context, used_quotes = set(), set(), set()
    for split, count in TOTALS.items():
        rows = examples_for(buckets[split], split, count, rng, unique_topics)
        questions = {tuple(LEXEMES.findall(normalize(row["question"]))) for row in rows}
        contexts = {group_key(passages[key]) for row in rows for key in row["sources"]}
        quotes = {normalize(passages[key]["quote"]) for row in rows for key in row["sources"]}
        if len(questions) != count or seen & questions or used_context & contexts or used_quotes & quotes:
            raise ValueError(f"Vazamento ou duplicata na divisão {split}")
        for row in rows:
            for claim in row["claims"]:
                for key in claim["citations"]:
                    source = passages[key]
                    if key not in row["sources"] or claim["text"] not in source["snapshot"][source["start"]:source["end"]]:
                        raise ValueError(f"Citação inválida em {row['id']}")
        seen.update(questions)
        used_context.update(contexts)
        used_quotes.update(quotes)
        report["splits"][split] = {
            "rows": count, "context_documents": len(contexts),
            "target_documents": len({row["target_document"] for row in rows}),
            "unique_positive_answers": len({row["claims"][0]["text"] for row in rows if row["claims"]}),
            "labels": dict(Counter(row["expected"] for row in rows)),
            "families": dict(Counter(row["family"] for row in rows)),
        }
        with (args.out / f"{split}.jsonl").open("w", encoding="utf-8") as mlx, (
            args.out / f"benchmark-{split}.jsonl"
        ).open("w", encoding="utf-8") as bench:
            for row in rows:
                sources = [{**passages[key], "id": str(i)} for i, key in enumerate(row["sources"], 1)]
                id_map = {key: source["id"] for key, source in zip(row["sources"], sources)}
                response = {"claims": [
                    {"text": claim["text"], "source_ids": [id_map[key] for key in claim["citations"]]}
                    for claim in row["claims"]
                ], "missing": row["missing"]}
                messages = [
                    {"role": "system", "content": DIRECTIVE},
                    {"role": "user", "content": model_input(row["question"], sources)},
                    {"role": "assistant", "content": json.dumps(response, ensure_ascii=False)},
                ]
                mlx.write(json.dumps({"messages": messages}, ensure_ascii=False) + "\n")
                bench.write(json.dumps(row, ensure_ascii=False) + "\n")
    write_json(args.out / "audit.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
