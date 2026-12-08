"""Generate fictional Portuguese contract fixtures for the local documents demo."""
from contextlib import closing
from io import BytesIO
from pathlib import Path

from docx import Document
from PIL import ImageEnhance
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from scripts.ingest import ROOT

DEST = ROOT / "data" / "documentos"
CLAUSES = [
    ("1", "Partes", "A Oficina Horizonte é a CONTRATANTE. A Vereda Suporte é a CONTRATADA. Ambas as empresas são fictícias."),
    ("2", "Objeto e obrigações", "A CONTRATADA presta suporte remoto mensal. A CONTRATANTE fornece os acessos necessários para a execução do serviço."),
    ("3", "Pagamento e reajuste", "Os valores mensais estão na tabela de preços da página 2. O pagamento vence no dia 10 de cada mês. O reajuste é anual pelo IPCA."),
    ("4", "Vigência e renovação", "A vigência é de 12 meses a partir da assinatura. A renovação depende de acordo escrito entre as partes."),
    ("5", "Rescisão e aviso prévio", "A rescisão imotivada exige aviso prévio por escrito de {notice} dias corridos."),
    ("6", "Multa e atraso", "O atraso no pagamento sujeita a CONTRATANTE a multa de 2% sobre a parcela em atraso."),
    ("7", "Prazo de atendimento", "Os prazos de atendimento serão definidos no Anexo II. Este contrato faz referência ao anexo de níveis de serviço."),
    ("8", "Confidencialidade", "As partes mantêm sigilo sobre as informações trocadas durante a execução dos serviços."),
]


def pricing(price):
    return [("Plano", "Preço mensal", "Horas de suporte"), ("Essencial", price, "8 horas"),
            ("Profissional", "R$ 2.400,00", "20 horas")]


def wrap(pdf, text, width):
    line = ""
    for word in text.split():
        candidate = f"{line} {word}".strip()
        if line and pdf.stringWidth(candidate, "Helvetica", 11) > width:
            yield line
            line = word
        else:
            line = candidate
    if line:
        yield line


def title(pdf, heading, page, revision):
    pdf.setFillColor(colors.HexColor("#302047"))
    pdf.rect(0, A4[1] - 100, A4[0], 100, fill=1, stroke=0)
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 19)
    pdf.drawString(51, A4[1] - 53, heading)
    pdf.setFont("Helvetica", 10)
    pdf.drawString(51, A4[1] - 74, f"Exemplo fictício para revisão documental   /   Versão {revision}")
    pdf.setFillColor(colors.HexColor("#514464"))
    pdf.setFont("Helvetica", 9)
    pdf.drawString(51, 34, f"Lastro | Contrato demonstrativo                                  Página {page} de 2")


def make_pdf(filename, notice, price, revision):
    pdf = canvas.Canvas(str(DEST / filename), pagesize=A4, invariant=True)
    title(pdf, "Contrato de prestação de serviços", 1, revision)
    y = A4[1] - 129
    for number, heading, template in CLAUSES:
        pdf.setFillColor(colors.HexColor("#47326C"))
        pdf.setFont("Helvetica-Bold", 12)
        pdf.drawString(51, y, f"Cláusula {number}. {heading}")
        pdf.setFillColor(colors.HexColor("#251F2E"))
        pdf.setFont("Helvetica", 11)
        y -= 18
        for line in wrap(pdf, template.format(notice=notice), A4[0] - 102):
            pdf.drawString(51, y, line)
            y -= 15
        y -= 23
    pdf.showPage()

    title(pdf, "Tabela de preços", 2, revision)
    x = [51, 224, 376, 544]
    top = A4[1] - 145
    height = 38
    rows = pricing(price)
    pdf.setFillColor(colors.HexColor("#EEE7FC"))
    pdf.rect(x[0], top - height, x[-1]-x[0], height, fill=1, stroke=0)
    pdf.setStrokeColor(colors.HexColor("#81739B"))
    pdf.setLineWidth(.7)
    for boundary in x:
        pdf.line(boundary, top, boundary, top - len(rows)*height)
    for i, row in enumerate(rows):
        y = top - i*height
        pdf.line(x[0], y, x[-1], y)
        pdf.setFillColor(colors.HexColor("#251F2E"))
        pdf.setFont("Helvetica-Bold" if i == 0 else "Helvetica", 11)
        for column, value in enumerate(row):
            pdf.drawString(x[column]+11, y-24, value)
    pdf.line(x[0], top-len(rows)*height, x[-1], top-len(rows)*height)
    pdf.showPage()
    pdf.save()


def make_scan():
    import pypdfium2 as pdfium

    pdf = canvas.Canvas(str(DEST / "contrato-digitalizado.pdf"), pagesize=A4, invariant=True)
    with pdfium.PdfDocument(DEST / "contrato.pdf") as original:
        for page in original:
            with closing(page):
                with closing(page.render(scale=2.15)) as bitmap:
                    image = ImageEnhance.Contrast(bitmap.to_pil().convert("RGB")).enhance(.86)
                    stream = BytesIO()
                    image.save(stream, format="JPEG", quality=78)
                    stream.seek(0)
                    pdf.drawImage(ImageReader(stream), 0, 0, *A4)
                    pdf.showPage()
    pdf.save()


def make_docx():
    doc = Document()
    doc.add_heading("Contrato de prestação de serviços", 0)
    for number, heading, template in CLAUSES:
        doc.add_heading(f"Cláusula {number}. {heading}", 1)
        doc.add_paragraph(template.format(notice=30))
    doc.add_heading("Tabela de preços", 1)
    table = doc.add_table(rows=0, cols=3)
    for row in pricing("R$ 1.200,00"):
        for cell, value in zip(table.add_row().cells, row):
            cell.text = value
    doc.save(DEST / "contrato.docx")


if __name__ == "__main__":
    DEST.mkdir(parents=True, exist_ok=True)
    make_pdf("contrato.pdf", 30, "R$ 1.200,00", 1)
    make_pdf("contrato-revisado.pdf", 60, "R$ 1.450,00", 2)
    make_scan()
    make_docx()
