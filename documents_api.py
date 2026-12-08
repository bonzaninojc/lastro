"""Same-origin, in-memory document sessions on the local Lastro server."""
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
import json
from secrets import token_urlsafe
from threading import BoundedSemaphore, Event, Lock, Thread
from time import monotonic
from urllib.parse import unquote, urlsplit

from document_analysis import compare, question_answer, review
from document_reader import DocumentError, ROOT, UPLOAD_LIMIT, model_ready, read_document, render_pdf_page

TTL = 60 * 30
MAX_DOCUMENTS = 12
SLOTS = BoundedSemaphore(2)
DEMO_DIR = ROOT / "data" / "documentos"
DEMOS = {"pdf":"contrato.pdf", "scan":"contrato-digitalizado.pdf",
         "docx":"contrato.docx", "revised":"contrato-revisado.pdf"}


class Sessions:
    def __init__(self):
        self.documents = {}
        self.lock = Lock()
        self.started = False

    def purge(self):
        now = monotonic()
        for token, (deadline, _) in list(self.documents.items()):
            if now >= deadline:
                del self.documents[token]

    def sweeper(self):
        shutdown = Event()
        while not shutdown.wait(30):
            with self.lock:
                self.purge()

    def add(self, doc):
        with self.lock:
            self.purge()
            if len(self.documents) >= MAX_DOCUMENTS:
                raise DocumentError("Há muitos documentos abertos. Limpe uma sessão e tente novamente.")
            key = token_urlsafe(24)
            self.documents[key] = (monotonic() + TTL, doc)
            if not self.started:
                self.started = True
                Thread(target=self.sweeper, name="lastro-document-expiry", daemon=True).start()
            return key

    def get(self, key):
        with self.lock:
            self.purge()
            info = self.documents.get(key)
            if not info:
                raise DocumentError("Documento encerrado ou expirado. Abra o arquivo novamente.")
            doc = info[1]
            self.documents[key] = (monotonic() + TTL, doc)
            return doc

    def delete(self, keys):
        with self.lock:
            for key in keys:
                if isinstance(key, str):
                    self.documents.pop(key, None)


SESSIONS = Sessions()


def capabilities():
    return {"pdf": bool(find_spec("pdfplumber") and find_spec("pypdfium2")),
            "docx": bool(find_spec("docx")),
            "docling": bool(find_spec("docling") and model_ready("docling")),
            "paddle": bool(find_spec("paddleocr") and model_ready("paddle")),
            "max_mb": UPLOAD_LIMIT // (1024*1024), "expiry_minutes": TTL//60}


def summary(doc, token):
    return {"token":token, **{key:doc[key] for key in ("name","kind","page_count","methods","warnings")},
            "blocks":len(doc["blocks"])}


def body(handler, limit, allow_empty=False):
    try:
        size = int(handler.headers.get("Content-Length","0"))
    except ValueError as e:
        raise DocumentError("Tamanho de requisição inválido.") from e
    if size < 0 or size > limit or (not size and not allow_empty):
        handler.close_connection = True
        raise DocumentError(f"Envie um corpo de até {limit} bytes.")
    incoming = handler.rfile.read(size)
    if len(incoming) != size:
        raise DocumentError("Envio interrompido.")
    return incoming


def clean_name(value):
    name = Path(unquote(value or "").replace("\\","/")).name[:160]
    return "".join(c for c in name if c.isprintable()) or "documento"


def read_upload(handler, action, args=None):
    if not SLOTS.acquire(blocking=False):
        handler.close_connection = True
        return handler.reply({"error":"O leitor local está ocupado. Tente novamente em instantes."},503)
    try:
        if action == "upload":
            payload = body(handler, UPLOAD_LIMIT)
            name = clean_name(handler.headers.get("X-Lastro-Filename"))
        else:
            name = DEMOS.get(args.get("example"))
            if not name:
                raise DocumentError("Exemplo desconhecido.")
            payload = (DEMO_DIR / name).read_bytes()
        doc = read_document(payload, name)
        key = SESSIONS.add(doc)
        return handler.reply(summary(doc, key),201)
    finally:
        SLOTS.release()


def document_post(handler, action):
    origin = handler.headers.get("Origin")
    if origin and urlsplit(origin).netloc != handler.headers.get("Host"):
        handler.close_connection = True
        return handler.reply({"error":"Use o endereço local do Lastro."},403)
    handler.connection.settimeout(50)
    try:
        if action == "upload":
            return read_upload(handler,action)
        args = json.loads(body(handler, 8192))
        if not isinstance(args,dict):
            raise DocumentError("Dados inválidos.")
        if action == "demo":
            return read_upload(handler,action,args)
        if action == "clear":
            keys = args.get("tokens")
            if not isinstance(keys,list) or len(keys)>12:
                raise DocumentError("Sessão inválida.")
            SESSIONS.delete(keys)
            return handler.reply({"cleared":True})
        if action not in {"page","question","review","compare"}:
            return handler.reply({"error":"Rota não encontrada."},404)
        if not isinstance(args.get("token"),str) or len(args["token"])>80:
            raise DocumentError("Abra um documento.")
        doc = SESSIONS.get(args["token"])
        if action == "page":
            number = args.get("page")
            if doc["kind"]!="pdf" or type(number) is not int or not 1<=number<=doc["page_count"]:
                raise DocumentError("Página fora do documento.")
            image = render_pdf_page(doc["blob"],number)
            stream = BytesIO()
            image.save(stream,format="PNG")
            return handler.reply(stream.getvalue(), mime="image/png")
        if action == "question":
            question = args.get("question")
            if not isinstance(question,str) or not 2<=len(question.strip())<=900:
                raise DocumentError("Digite uma pergunta de 2 a 900 caracteres.")
            return handler.reply(question_answer(doc,question.strip()))
        if action == "review":
            return handler.reply(review(doc))
        if not isinstance(args.get("revised"),str):
            raise DocumentError("Abra uma segunda versão.")
        return handler.reply(compare(doc,SESSIONS.get(args["revised"])))
    except (DocumentError,TypeError,ValueError,TimeoutError) as error:
        message = str(error) if isinstance(error,DocumentError) else "Não foi possível ler a solicitação."
        return handler.reply({"error":message},400)
