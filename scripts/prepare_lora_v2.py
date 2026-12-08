"""Build a balanced, document-separated experiment using source IDs as targets."""
import json
from collections import Counter
from pathlib import Path

from app import INDEX, model_input
from scripts.ingest import read
from scripts.prepare_lora import duplicate_check, write_json

DIRECTIVE = (
    'Responda à pergunta em português com base nos trechos. Produza somente JSON com claims '
    '(lista de {text, source_ids}) e missing (texto). Use em source_ids os IDs numéricos exatos, como strings. '
    'Com evidência suficiente, escreva conclusões e deixe missing vazio. Com evidência insuficiente, '
    'deixe claims vazio e explique em missing qual evidência falta.'
)

EXTRA = [
    ("Que dispositivo trata da participação de menor no furto examinado?", "resp1947-ementa", "Faltam a descrição dos fatos e o dispositivo solicitado."),
    ("O voto diz que o acusado já cumpriu todas as penas anteriores?", "resp2198-voto", "Falta a informação sobre o cumprimento das condenações anteriores."),
    ("Qual foi a data do crime considerado no processo de dosimetria?", "t585-integral", "Falta a data do fato no processo perguntado."),
    ("Qual é a taxa de comparecimento exigida no livramento condicional?", "t585-parcial", "Faltam as regras e condições do livramento condicional."),
    ("A pena-base foi aumentada por maus antecedentes neste caso?", "resp2198-ementa", "Falta a parte do julgamento sobre a pena-base."),
    ("A qualificadora de rompimento de obstáculo foi afastada?", "resp1947-ementa", "Falta o trecho sobre a qualificadora."),
    ("A tese informa o valor mínimo de uma condenação em multa?", "t1172", "Falta uma fonte sobre o cálculo da multa."),
    ("O trecho define o regime inicial em caso de confissão?", "t585-parcial", "Faltam os fundamentos sobre o regime inicial."),
]


def main():
    splits = read("experiment.json")
    for number, (question, source, missing) in enumerate(EXTRA, 19):
        splits["train"].append(dict(id=f"train-{number}", question=question, sources=[source],
                                    claims=[], missing=missing, expected="insufficient"))
    out = Path("runs/training-v2")
    for split, rows in splits.items():
        for row in rows:
            context = [INDEX.passages[key] for key in row["sources"]]
            aliases = {source["id"]: str(number) for number, source in enumerate(context, 1)}
            numbered = [{**source, "id": aliases[source["id"]]} for source in context]
            response = {"claims": [
                {"text": claim["text"], "source_ids": [aliases[key] for key in claim["citations"]]}
                for claim in row["claims"]
            ], "missing": row["missing"]}
            row["context"] = context
            row["messages"] = [
                {"role": "system", "content": DIRECTIVE},
                {"role": "user", "content": model_input(row["question"], numbered)},
                {"role": "assistant", "content": json.dumps(response, ensure_ascii=False)},
            ]
    audit = duplicate_check(splits)
    audit["balance"] = {split: dict(Counter(row["expected"] for row in rows)) for split, rows in splits.items()}
    assert not audit["cross_split_question_jaccard_ge_0_75"]
    write_json(out / "split-audit.json", audit)
    write_json(out / "frozen.json", splits)
    for split, rows in splits.items():
        (out / f"{split}.jsonl").write_text("".join(
            json.dumps({"messages": row["messages"]}, ensure_ascii=False) + "\n" for row in rows
        ), encoding="utf-8")
    print(audit, flush=True)


if __name__ == "__main__":
    main()
