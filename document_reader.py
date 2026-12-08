"""Local document extraction and page-relative evidence for Lastro."""
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re
from threading import RLock
import unicodedata
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / "runs" / "documents-models"
PAGE_LIMIT = 30
UPLOAD_LIMIT = 8 * 1024 * 1024
BLOCK_LIMIT = 2500
PDF_LOCK = RLock()
MODEL_LOCK = RLock()
CLAUSE_RE = re.compile(r"^(?:cl[áa]usula\s+(\d+(?:\.\d+)*)|(?=\d+\.\s+[A-ZÀ-Ü])(\d+)\.)\s*[.ªº:–-]?\s*", re.I)
ANNEX_HEADING = re.compile(r"^anexo\s+([ivxlcdm]+|[a-z]|\d+)(?=\s*[:.\-–—]|\s*$)", re.I)


class DocumentError(ValueError):
    pass


def clean(text):
    return " ".join((text or "").split())


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))


def bounding(box, size):
    if not box:
        return None
    x0, y0, x1, y1 = box
    width, height = size
    if not width or not height:
        return None
    bounded = [max(0., min(1., float(v)/d)) for v, d in zip((x0, y0, x1, y1), (width, height, width, height))]
    return [round(v, 6) for v in bounded] if bounded[0] < bounded[2] and bounded[1] < bounded[3] else None


def block(text, page=None, box=None, kind="text", method="texto nativo", **extra):
    return {"text": clean(text), "page": page, "boxes": [box] if box else [],
            "kind": kind, "method": method, **extra}


def join_boxes(boxes):
    if not boxes:
        return None
    return [min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes)]


def table_blocks(rows, boxes, page, method, header=None):
    output = []
    headings = [clean(x) for x in (header or [])]
    for index, (cells, box) in enumerate(zip(rows, boxes), 1):
        cells = [clean(cell) for cell in cells]
        if not any(cells):
            continue
        output.append(block(" | ".join(cells), page, box, "table", method,
                            cells=cells, headers=headings, row=index,
                            table_header=bool(headings and cells == headings and index == 1)))
    return output


def pdf_geometry(page, bounds):
    if not bounds:
        return None
    # pdfplumber reports top-origin positions relative to the MediaBox. PDFium renders the CropBox.
    left, top, right, bottom = page.bbox
    return bounding((bounds[0]-left, bounds[1]-top, bounds[2]-left, bounds[3]-top),
                    (right-left, bottom-top))


def native_pages(payload):
    import pdfplumber

    pages = {}
    with pdfplumber.open(BytesIO(payload)) as pdf:
        if not 1 <= len(pdf.pages) <= PAGE_LIMIT:
            raise DocumentError(f"Use um PDF com até {PAGE_LIMIT} páginas.")
        for number, raw_page in enumerate(pdf.pages, 1):
            crop = raw_page.cropbox
            page = raw_page.crop(crop, strict=False) if crop and crop != raw_page.bbox else raw_page
            tables = page.find_tables()
            items = []
            for table in tables:
                rows = table.extract()
                items.extend(table_blocks(rows, [pdf_geometry(page, row.bbox) for row in table.rows],
                                          number, "texto nativo", rows[0] if len(rows) > 1 else None))
            for line in page.extract_text_lines(layout=False, return_chars=False):
                x = (line["x0"]+line["x1"])/2
                y = (line["top"]+line["bottom"])/2
                if any(a <= x <= c and b <= y <= d for a,b,c,d in (t.bbox for t in tables)):
                    continue
                items.append(block(line["text"], number,
                                   pdf_geometry(page,(line["x0"],line["top"],line["x1"],line["bottom"]))))
            pages[number] = sorted(items, key=lambda item: (item["boxes"][0][1],item["boxes"][0][0])
                                    if item["boxes"] else (1,1))
    return pages


def render_pdf_page(payload, number, target=1150):
    import pypdfium2 as pdfium

    with PDF_LOCK, pdfium.PdfDocument(payload) as pdf:
        if not 1 <= number <= len(pdf):
            raise DocumentError("Página fora do documento.")
        with closing(pdf[number-1]) as page:
            width, height = page.get_size()
            scale = target / max(width, height, 1)
            with closing(page.render(scale=scale)) as bitmap:
                return bitmap.to_pil().convert("RGB")


@lru_cache(maxsize=1)
def docling_converter():
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    options = PdfPipelineOptions(artifacts_path=MODELS/"docling", do_ocr=False,
                                 do_table_structure=True, enable_remote_services=False,
                                 document_timeout=45)
    return DocumentConverter(allowed_formats=[InputFormat.PDF],
                             format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})


def docling_pages(payload, name):
    from docling.datamodel.base_models import DocumentStream
    from docling_core.types.doc import TableItem

    with MODEL_LOCK:
        document = docling_converter().convert(DocumentStream(name=name, stream=BytesIO(payload)),
                                               max_num_pages=PAGE_LIMIT, max_file_size=UPLOAD_LIMIT,
                                               raises_on_error=False).document
    result = {}
    for item, _level in document.iterate_items():
        label = item.label.value
        if label in {"page_header","page_footer","picture","form","key_value_region"}:
            continue
        for prov in getattr(item,"prov", []):
            page = document.pages.get(prov.page_no)
            if not page or not page.size:
                continue
            size = (page.size.width, page.size.height)
            def coords(bbox):
                return bounding(bbox.to_top_left_origin(size[1]).as_tuple(), size) if bbox else None

            box = coords(prov.bbox)
            if isinstance(item, TableItem):
                grid = item.data.grid
                values = [[cell.text for cell in row] for row in grid]
                headers = values[0] if grid and any(cell.column_header for cell in grid[0]) else None
                row_boxes = [join_boxes([bounds for cell in row if (bounds := coords(cell.bbox))]) or box
                             for row in grid]
                result.setdefault(prov.page_no, []).extend(
                    table_blocks(values,row_boxes,prov.page_no,"Docling / TableFormer",headers))
            else:
                text = getattr(item,"text","")
                span = prov.charspan
                if len(item.prov) > 1 and span and span[1]>span[0]:
                    text = text[span[0]:span[1]]
                if clean(text):
                    kind = "heading" if label in {"section_header","title"} else "text"
                    result.setdefault(prov.page_no, []).append(block(text,prov.page_no,box,kind,"Docling"))
    return result


@lru_cache(maxsize=1)
def paddle_engine():
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
    os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(ROOT / "runs" / "documents-paddlex"))
    from paddleocr import PaddleOCR

    model_dir = MODELS/"paddle"
    return PaddleOCR(
        text_detection_model_name="PP-OCRv5_mobile_det",
        text_recognition_model_name="latin_PP-OCRv5_mobile_rec",
        text_detection_model_dir=str(model_dir/"PP-OCRv5_mobile_det"),
        text_recognition_model_dir=str(model_dir/"latin_PP-OCRv5_mobile_rec"),
        use_doc_orientation_classify=False, use_doc_unwarping=False,
        use_textline_orientation=False, text_det_limit_side_len=1800, text_det_limit_type="max",
        device="cpu", enable_mkldnn=False, cpu_threads=3,
    )


def paddle_page(payload, number, reconstruct_tables=True):
    import numpy as np

    image = render_pdf_page(payload, number, target=1900)
    pixels = np.asarray(image)[:,:,::-1].copy()
    with MODEL_LOCK:
        results = paddle_engine().predict(pixels)
    items = []
    for res in results:
        for text, score, polygon in zip(res["rec_texts"], res["rec_scores"], res["rec_polys"]):
            if not clean(text) or float(score) < .30:
                continue
            box = bounding((min(p[0] for p in polygon),min(p[1] for p in polygon),
                            max(p[0] for p in polygon),max(p[1] for p in polygon)),image.size)
            if box:
                items.append(block(text,number,box,method="PaddleOCR PP-OCRv5",confidence=round(float(score),3)))
    if not reconstruct_tables:
        return items
    # Combine visually aligned cells only when at least two rows repeat the geometry.
    rows = []
    for item in sorted(items,key=lambda i:(sum(i["boxes"][0][1::2]),i["boxes"][0][0])):
        box = item["boxes"][0]
        center = (box[1]+box[3])/2
        if rows and abs(center-rows[-1][0]) <= .007:
            rows[-1][1].append(item)
        else:
            rows.append((center,[item]))
    rebuilt = []
    for index, (_, cells) in enumerate(rows):
        cells.sort(key=lambda c:c["boxes"][0][0])
        repeated = False
        if len(cells)>1:
            for _, other in rows[max(0,index-2):index] + rows[index+1:index+3]:
                if len(other)==len(cells) and abs(other[0]["boxes"][0][1]-cells[0]["boxes"][0][1]) < .12:
                    lefts = sorted(o["boxes"][0][0] for o in other)
                    if all(abs(a-b)<.05 for a,b in zip(lefts,(c["boxes"][0][0] for c in cells))):
                        repeated = True
                        break
        if repeated:
            values = [c["text"] for c in cells]
            prior = rebuilt[-1] if rebuilt and rebuilt[-1]["kind"] == "table" else None
            if prior and cells[0]["boxes"][0][1]-prior["boxes"][0][3] > .10:
                prior = None
            headers = prior["headers"] if prior else values
            rebuilt.append(block(" | ".join(values),number,join_boxes([c["boxes"][0] for c in cells]),
                                 "table","PaddleOCR PP-OCRv5",confidence=min(c["confidence"] for c in cells),
                                 cells=values,headers=headers,row=prior["row"]+1 if prior else 1,
                                 table_header=prior is None))
        else:
            rebuilt.extend(cells)
    return rebuilt


def model_ready(kind):
    if kind=="docling":
        return any((MODELS/"docling").glob("**/model.safetensors")) and any((MODELS/"docling").glob("**/tm_config.json"))
    return all((MODELS/"paddle"/name/file).is_file()
               for name in ("PP-OCRv5_mobile_det","latin_PP-OCRv5_mobile_rec")
               for file in ("inference.json","inference.pdiparams"))


def read_pdf(payload, name, mode="auto"):
    native = native_pages(payload)
    pages = {page:list(items) for page,items in native.items()}
    warnings = []
    if mode != "native" and any(native.values()) and model_ready("docling"):
        try:
            converted = docling_pages(payload,name)
            for num, items in native.items():
                processed = converted.get(num,[])
                if processed and sum(len(x["text"]) for x in processed) >= .60*sum(len(x["text"]) for x in items):
                    if any(x["kind"]=="table" for x in items) and not any(x["kind"]=="table" for x in processed):
                        # Preserve detected rows and skip duplicate table content.
                        boxes=[b for x in items if x["kind"]=="table" for b in x["boxes"]]
                        processed=[x for x in processed if not any(covers_center(b,c) for b in boxes for c in x["boxes"])]
                        processed.extend(x for x in items if x["kind"]=="table")
                    pages[num]=processed
        except Exception as e:
            if mode=="docling":
                raise DocumentError(f"Docling não conseguiu processar este PDF ({type(e).__name__}).") from e
            warnings.append("O Docling não concluiu a extração. Foram usados os trechos de texto nativo.")
    elif mode=="docling" and not model_ready("docling"):
        raise DocumentError("Os modelos de layout e tabela do Docling ainda não estão instalados.")

    unread = []
    for number, items in native.items():
        letters=sum(sum(c.isalnum() for c in x["text"]) for x in items)
        if letters >= 35:
            continue
        if model_ready("paddle") and mode!="native":
            try:
                found=paddle_page(payload,number)
            except Exception as e:
                warnings.append(f"O OCR da página {number} não concluiu ({type(e).__name__}).")
            else:
                if found:
                    pages[number]=found
                    continue
        if not items or letters < 10:
            unread.append(number)
    if unread:
        warnings.append("Páginas sem texto utilizável: " + ", ".join(map(str,unread)) + ".")
    return [x for page in pages.values() for x in page],len(pages),warnings


def covers_center(outer, inner):
    x=(inner[0]+inner[2])/2
    y=(inner[1]+inner[3])/2
    return outer[0]<=x<=outer[2] and outer[1]<=y<=outer[3]


def read_docx(payload):
    from docx import Document
    from docx.table import Table

    with ZipFile(BytesIO(payload)) as zipped:
        files=zipped.infolist()
        if len(files)>400 or sum(x.file_size for x in files)>35*1024*1024:
            raise DocumentError("O DOCX descompactado excede o tamanho permitido.")
        if "word/document.xml" not in zipped.namelist():
            raise DocumentError("O arquivo precisa ser um DOCX válido.")
    doc=Document(BytesIO(payload))
    blocks=[]
    for node in doc.iter_inner_content():
        if isinstance(node,Table):
            rows=[[cell.text for cell in row.cells] for row in node.rows]
            blocks.extend(table_blocks(rows,[None]*len(rows),None,"DOCX",rows[0] if len(rows)>1 else None))
        elif clean(node.text):
            heading=node.style.name.startswith(("Heading","Title","Título"))
            blocks.append(block(node.text,kind="heading" if heading else "text",method="DOCX"))
    return blocks,0,[]


def structure(blocks, digest):
    section=""
    clause=None
    annex=None
    annexes=set()
    counters={}
    for item in blocks:
        text=item["text"]
        match=CLAUSE_RE.match(text) if item["kind"]!="table" else None
        heading_annex=ANNEX_HEADING.match(text) if item["kind"]!="table" else None
        if match:
            clause=next(x for x in match.groups() if x)
            section=text
            item["kind"]="heading"
        elif heading_annex or (item["kind"]=="heading" and not clause):
            section=text
            if heading_annex:
                annex=fold(heading_annex[1])
                annexes.add(annex)
                clause=None
                item["kind"]="heading"
        if item["kind"]=="table":
            item["section"]="Tabela"
        else:
            item["section"]=section
            item["clause"]=clause
        if annex:
            item["annex"]=annex
        page=item["page"] or 0
        counters[page]=counters.get(page,0)+1
        item["id"]=f"{digest[:12]}-{page}-{counters[page]}"
        item["locator"]=f"Página {page}" if page else (item["section"] or "Trecho do DOCX")
        if item["kind"]=="table":
            item["locator"] += f" · linha {item['row']} da tabela"
        elif page and item.get("clause"):
            item["locator"] += f" · cláusula {item['clause']}"
    return annexes


def read_document(payload, name, mode="auto"):
    if not payload or len(payload)>UPLOAD_LIMIT:
        raise DocumentError("Envie um arquivo de até 8 MB.")
    try:
        if payload.lstrip().startswith(b"%PDF-") and name.lower().endswith(".pdf"):
            kind="pdf"
            blocks,count,warnings=read_pdf(payload,name,mode)
        elif payload.startswith(b"PK\x03\x04") and name.lower().endswith(".docx"):
            kind="docx"
            blocks,count,warnings=read_docx(payload)
        else:
            raise DocumentError("Envie um PDF ou DOCX válido.")
    except DocumentError:
        raise
    except ImportError as e:
        raise DocumentError("Instale as dependências da análise documental.") from e
    except Exception as e:
        raise DocumentError("O arquivo está protegido, incompleto ou não pôde ser lido.") from e
    blocks=[i for i in blocks if i["text"]]
    if len(blocks)>BLOCK_LIMIT or sum(len(i["text"]) for i in blocks)>650000:
        raise DocumentError("O documento tem texto demais para a sessão local.")
    digest=sha256(payload).hexdigest()
    annexes=structure(blocks,digest)
    if not blocks:
        warnings.append("O documento não trouxe trechos que possam ser citados. Verifique se o OCR está instalado.")
    return {"blob":payload,"name":name,"kind":kind,"page_count":count,"blocks":blocks,
            "annexes":annexes,"warnings":warnings,"methods":sorted({i["method"] for i in blocks})}
