"""Run the Lastro document regressions and optional OmniDocBench OCR spot check."""
import argparse
from io import BytesIO
import json
from pathlib import Path
from time import perf_counter
from unicodedata import normalize

from PIL import Image
from docx import Document
from document_analysis import compare, question_answer, review
from document_reader import ROOT, bounding, clean, covers_center, paddle_page, read_document

FIXTURES = ROOT/"data"/"documentos"
OMNI_REPO = "opendatalab/OmniDocBench"
OMNI_REV = "aa1ee96d106dbe53d0ae59474d75c6e6d9b53fec"
OMNI_IMAGES = (
    "page-a32698bb-e3ae-49bc-b3af-203fb77b2bdf.png",
    "page-4431f432-9e71-46d3-a5ea-4d705ad163a8.png",
    "page-f9583127-1277-4424-be9d-35430e0aedd6.png",
)
CASES = (
    ("Qual o aviso prévio para cancelar?", "answered", "30 dias corridos", 1),
    ("Quanto custa o plano Essencial?", "answered", "1.200,00", 2),
    ("Quanto custa o plano Profissional?", "answered", "2.400,00", 2),
    ("Qual o prazo de atendimento?", "partial", "Anexo II", 1),
    ("Cadê o Anexo II?", "partial", "Anexo II", 1),
    ("Quanto custa o plano Premium?", "insufficient", "", None),
    ("A cláusula é abusiva?", "insufficient", "", None),
    ("Tem multa para cancelar?", "insufficient", "", None),
)


def fixture_eval():
    results = {}
    docs = {}
    for name in ("contrato.pdf", "contrato-digitalizado.pdf", "contrato.docx", "contrato-revisado.pdf"):
        start = perf_counter()
        doc = read_document((FIXTURES/name).read_bytes(), name)
        elapsed = perf_counter()-start
        docs[name] = doc
        if name == "contrato-revisado.pdf":
            continue
        sources = {item["id"]: item for item in doc["blocks"]}
        cases = []
        for query, status, value, page in CASES:
            answer = question_answer(doc, query)
            citations = [source for item in answer["claims"] for source in item["sources"]]
            expected_page = page if doc["kind"] == "pdf" else None
            traceable = all(s["text"] == sources.get(s["id"],{}).get("text")
                            and s["boxes"] == sources[s["id"]]["boxes"] for s in citations)
            evidence = any(value in s["text"] and s["page"] == expected_page
                           and (expected_page is None or s["boxes"]) for s in citations) if value else not citations
            cases.append({"question":query, "status":answer["status"], "citations":len(citations),
                          "passed":answer["status"]==status and traceable and bool(evidence)})
        results[name] = {"methods":doc["methods"],"extraction_s":round(elapsed,3),"cases":cases,
                         "review_flags_annex":any(i["title"]=="Anexo II" for i in review(doc)["missing_annexes"])}
    changes = compare(docs["contrato.pdf"],docs["contrato-revisado.pdf"])
    pairs = [(i["before"]["text"],i["after"]["text"]) for i in changes["changes"]]
    results["comparison"] = {"changes":len(pairs),"matched_units":changes["matched_units"],
                             "checked":any("30 dias" in a and "60 dias" in b for a,b in pairs)
                             and any("1.200,00" in a and "1.450,00" in b for a,b in pairs)}
    return results


def annex_eval():
    docx = Document()
    docx.add_paragraph("Aplicam-se os prazos indicados no Anexo II.")
    docx.add_heading("Anexo II — Atendimento",level=1)
    docx.add_paragraph("O retorno inicial ocorre em até quatro horas úteis.")
    docx.add_heading("Anexo III",level=1)
    data = BytesIO()
    docx.save(data)
    doc = read_document(data.getvalue(),"anexos.docx")
    present = question_answer(doc,"O que diz o Anexo II?")
    empty = question_answer(doc,"O que diz o Anexo III?")
    return {
        "present_annex": present["status"]=="passages" and any(
            "quatro horas úteis" in source["text"]
            for claim in present["claims"] for source in claim["sources"]
        ),
        "empty_annex": empty["status"]=="partial" and not empty["claims"],
    }


def omni_inputs(target, download):
    if download:
        from huggingface_hub import hf_hub_download
        for file in ("OmniDocBench.json", *(f"images/{name}" for name in OMNI_IMAGES)):
            hf_hub_download(OMNI_REPO,file,repo_type="dataset",revision=OMNI_REV,local_dir=target)
    annotation_path = target/"OmniDocBench.json"
    return json.loads(annotation_path.read_text())


def omni_text(text):
    return clean(normalize("NFKC", text)).casefold()


def edit_distance(reference, prediction):
    previous = range(len(prediction)+1)
    for i, expected_char in enumerate(reference, 1):
        current = [i]
        for j, actual_char in enumerate(prediction, 1):
            current.append(min(previous[j]+1, current[-1]+1,
                               previous[j-1]+(expected_char!=actual_char)))
        previous = current
    return previous[-1]


def omni_eval(target, download):
    by_name = {item["page_info"]["image_path"]:item for item in omni_inputs(target,download)}
    scores = []
    for name in OMNI_IMAGES:
        item = by_name[name]
        info = item["page_info"]
        with Image.open(target/"images"/name) as picture:
            pdf = BytesIO()
            picture.convert("RGB").save(pdf,format="PDF")
        start = perf_counter()
        blocks = paddle_page(pdf.getvalue(),1,reconstruct_tables=False)
        elapsed = perf_counter()-start
        reference, errors, covered, regions = 0, 0, 0, 0
        for region in item["layout_dets"]:
            expected = omni_text(region.get("text") or "")
            if (region.get("category_type")!="text_block" or not expected or "$" in expected
                    or "\\" in expected or len(expected)<15 or region.get("ignore")):
                continue
            xs, ys = region["poly"][0::2], region["poly"][1::2]
            box = bounding((min(xs),min(ys),max(xs),max(ys)),(info["width"],info["height"]))
            children = [b for b in blocks if box and covers_center(box,b["boxes"][0])]
            children.sort(key=lambda b:(round(b["boxes"][0][1],3),b["boxes"][0][0]))
            actual = omni_text(" ".join(b["text"] for b in children))
            errors += edit_distance(expected,actual)
            reference += len(expected)
            covered += bool(actual)
            regions += 1
        attrs = info["page_attribute"]
        scores.append({"image":name,"layout":attrs["layout"],"domain":attrs["data_source"],
                       "regions":regions,"regions_with_prediction":covered,"reference_chars":reference,
                       "edit_distance":errors,"cer":round(errors/reference,4) if reference else None,
                       "ocr_seconds":round(elapsed,3)})
    return {"revision":OMNI_REV,"pages":scores}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--omnidocbench",action="store_true")
    parser.add_argument("--download",action="store_true",help="Download selected OmniDocBench artifacts")
    parser.add_argument("--output",type=Path,default=ROOT/"runs"/"documents-evaluation.json")
    args = parser.parse_args()
    fixtures = fixture_eval()
    annexes = annex_eval()
    report = {"fixtures":fixtures,"annexes":annexes}
    if args.omnidocbench:
        report["omnidocbench"] = omni_eval(ROOT/"runs"/"omnidocbench",args.download)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    for name, row in fixtures.items():
        if "cases" in row:
            print(name,sum(i["passed"] for i in row["cases"]),"/",len(row["cases"]),row["methods"])
    print(args.output)
    return int(not (fixtures["comparison"]["checked"] and all(annexes.values()) and all(row["review_flags_annex"]
               and all(i["passed"] for i in row["cases"]) for row in fixtures.values() if "cases" in row)))


if __name__ == "__main__":
    raise SystemExit(main())
