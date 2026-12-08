"""Exercise open queries, document holdouts and safe conversation boundaries."""
import argparse
import json
from pathlib import Path

from app import research
from scripts.prepare_lora import write_json


CASES = [
    ("fiscal-plain", "penas por fraude fiscal", "", "answered", {"fiscal-1", "fiscal-1-pena", "fiscal-2", "fiscal-2-pena"}),
    ("fiscal-variant", "quanto de cadeia dá sonegar imposto?", "", "answered", {"fiscal-1", "fiscal-2"}),
    ("fiscal-typo", "penas por fraudi fisca", "", "answered", {"fiscal-1", "fiscal-2"}),
    ("followup", "e a multa?", "penas por fraude fiscal", "answered", {"fiscal-8"}),
    ("new-topic", "e se foi golpe online?", "penas por fraude fiscal", "answered", {"cp-art-171-1"}),
    ("new-topic-rubric", "qual a pena por lesão corporal?", "penas por fraude fiscal", "answered", {"cp-art-129-1"}),
    ("threat", "uma pessoa me ameaçou, isso é crime?", "", "answered", {"cp-art-147-1"}),
    ("fraud", "qual a pena para quem comete golpe financeiro?", "", "answered", {"cp-art-171-1"}),
    ("association", "qual a pena por associação criminosa?", "", "answered", {"cp-art-288-1"}),
    ("robbery", "qual a pena por roubo?", "", "answered", {"cp-art-157-1"}),
    ("defamation", "qual a pena por difamação?", "", "answered", {"cp-art-139-1"}),
    ("homicide", "qual a pena por homicídio?", "", "answered", {"cp-art-121-1"}),
    ("law-reference", "art. 1º da Lei 8.137/1990", "", "answered", {"fiscal-1", "fiscal-1-pena"}),
    ("uncovered", "qual a previsão do tempo?", "", "insufficient", set()),
    ("execution", "Como pedir progressão de regime?", "", "partial", {"lep-112-0", "lep-112-17", "lep-66-5"}),
    ("remission", "trabalhar na cadeia reduz a pena?", "", "answered", {"lep-126-0", "lep-126-2", "lep-126-3"}),
    ("procedure", "art. 155 do CPP", "", "answered", {"cpp-155-0"}),
    ("tax-administration", "o que é obrigação tributária acessória?", "", "answered", {"ctn-113-2", "ctn-113-3"}),
    ("execution-historical", "qual era a regra de progressão em 20/04/2019?", "", "insufficient", set()),
    ("uncovered-exec", "Qual o prazo de prescrição para a infração disciplinar no presídio?", "", "insufficient", set()),
    ("family-partition", "No divórcio declararam um carro vendido meses antes. Só depois de assinar descobri que meu ex trocou o veículo por outro. Posso revisar o acordo?", "", "partial",
     {"stj-partilha-1662716", "cc-849", "cpc-966-4", "cc-1660-i", "cc-1659-ii", "stj-partilha-3111495"}),
    ("family-law-reference", "art. 1.660 do Código Civil", "", "answered", {"cc-1660-i"}),
    ("family-uncovered", "Como fica a guarda dos filhos no divórcio?", "", "insufficient", set()),
    ("family-explicit-criminal", "Qual a pena por falsidade ideológica num acordo de divórcio?", "", "answered", {"cp-art-299-1"}),
]

EXPECTED_ACTION = {
    "family-partition": "complete",
    "family-uncovered": "coverage",
    "execution": "complete",
    "uncovered": "edit",
}


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--mode", choices=["auto", "extractive", "ollama"], default="extractive")
    args.add_argument("--out", type=Path, default=Path("runs/conversation.json"))
    options = args.parse_args()
    rows = []
    for key, question, previous, expected, citations in CASES:
        result = research(question, mode=options.mode, previous=previous)
        actual = {source for claim in result["claims"] for source in claim["citations"]}
        reused = bool(result["trace"]["contextual_query"])
        actions = {step["action"] for step in result["suggestions"]}
        expected_action = EXPECTED_ACTION.get(key)
        passed = (result["status"] == expected and citations <= actual and (key != "followup" or reused)
                  and (not key.startswith("new-topic") or not reused)
                  and (not expected_action or expected_action in actions)
                  and (expected != "answered" or not actions))
        print(key, result["status"], result["generation"], "PASS" if passed else ", ".join(sorted(actual)), flush=True)
        rows.append({"id": key, "status": result["status"], "expected": expected, "expected_citations": sorted(citations),
                     "question": question, "previous_used": reused, "passed": passed, "generation": result["generation"],
                     "claims": result["claims"], "missing": result["missing"], "trace": result["trace"],
                     "elapsed_ms": result["elapsed_ms"], "fallback": result["fallback"]})
    write_json(options.out, {"mode": options.mode, "passed": sum(row["passed"] for row in rows),
                            "total": len(rows), "cases": rows})
    if options.mode == "extractive" and not all(row["passed"] for row in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
