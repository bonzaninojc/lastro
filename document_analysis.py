"""Evidence-first contract review, lookup, and version comparison."""
from collections import Counter, defaultdict
from math import log
import re

from document_reader import fold

CATEGORIES = {
    "partes": ("Partes", r"\b(?:partes|contratante|contratada|empresa|fornecedor)\b"),
    "obrigacoes": ("Objeto e obrigações", r"\b(?:obrigac\w*|responsabil\w*|entreg\w*|objeto|prestacao|fornece)\b"),
    "valores": ("Pagamento e valores", r"\b(?:pag\w*|venc\w*|prec\w*|cust\w*|valor\w*|remunera\w*|mensalidade|plano)\b"),
    "reajuste": ("Reajuste", r"\b(?:reajust\w*|ipca|igpm|inflacao|indice)\b"),
    "vigencia": ("Vigência e renovação", r"\b(?:vigen\w*|renova\w*|duracao|prorrog\w*)\b"),
    "rescisao": ("Rescisão e aviso prévio", r"\b(?:rescis\w*|rescind\w*|rescisa\w*|cancel\w*|desist\w*|encerr\w*|aviso previo|denunci\w*)\b"),
    "multa": ("Multa e atraso", r"\b(?:mult\w*|penalidad\w*|atras\w*|mora|juros)\b"),
    "atendimento": ("Prazos de atendimento", r"\b(?:atendimento|sla|nivel de servico|niveis de servico)\b"),
    "sigilo": ("Confidencialidade", r"\b(?:sigilo|confidencia\w*|segredo)\b"),
    "foro": ("Foro e controvérsias", r"\b(?:foro|arbitragem|comarca|controvers\w*)\b"),
}
PATTERNS={key:re.compile(regex) for key,(_,regex) in CATEGORIES.items()}
CLAUSE_QUERY = re.compile(r"\bclausula\s+(\d+(?:\.\d+)*)")
ANNEX = re.compile(r"\banexo\s+([ivxlcdm]+|[a-z]|\d+)\b", re.I)
LEGAL_VALIDITY = re.compile(r"\b(?:abusiv\w*|ilicit\w*|ilegal\w*|constitucional\w*|validade|"
                            r"e valid[ao]|posso processar|jurisprudencia|stj|stf|cnpj da empresa na receita)\b")
STOP=set("a o e ou da das de do dos em na nas no nos um uma ao aos as os se me por para pra "
         "quanto quantos quantas qual quais gostaria saber quero preciso fica consta diz documento contrato "
         "esta esse isto pode posso voce ele ela ali aqui tem existe tudo preciso quais nesse consulte".split())
WORDS=re.compile(r"[a-z0-9]+")
GENERIC_TABLE=set("preco precos tabela mensal mensalidade valor valores custo custa quanto pagar pagamento "
                  "plano planos faixa faixas item itens anexo horas hora suporte servico reais".split())


def terms(text):
    return {x for x in WORDS.findall(fold(text)) if x not in STOP}


def evidence(item, side=None):
    fields=("id","text","page","boxes","locator","kind","method","confidence","section","cells","headers","row")
    data={f:item[f] for f in fields if f in item}
    return {**data,"side":side} if side else data


def claim(title, text, items):
    return {"title":title,"text":text,"sources":[evidence(item) for item in items]}


def relevant_blocks(doc):
    return [item for item in doc["blocks"] if item["kind"]!="heading" and not item.get("table_header")]


def result(status, claims=(), missing="", next_step=None):
    return {"status":status,"claims":list(claims),"missing":missing,"next_step":next_step}


def absent_annexes(doc):
    references={}
    for item in doc["blocks"]:
        for match in ANNEX.finditer(fold(item["text"])):
            key=match[1]
            if key not in doc["annexes"]:
                references.setdefault(key,item)
    return references


def category_candidates(key, items, strict=False):
    search=PATTERNS[key]
    exact=[item for item in items if search.search(fold(item.get("section","")))]
    return exact if exact or strict else [item for item in items if search.search(fold(item["text"]))]


def group_passages(items, max_groups=3):
    grouped=defaultdict(list)
    for item in items:
        if item["kind"]=="table":
            key=item["id"]
        else:
            key=(item.get("clause"),item.get("section"),item["page"])
        grouped[key].append(item)
    return list(grouped.values())[:max_groups]


def passage_claim(title, items):
    picked=items[:5]
    return claim(title," ".join(item["text"] for item in picked),picked)


def table_answer(items, question_terms):
    table=[item for item in items if item["kind"]=="table"]
    if not table:
        return None
    distinctive=question_terms-GENERIC_TABLE
    matched=[row for row in table if distinctive & terms(row["cells"][0] if row["cells"] else "")]
    if matched:
        return result("answered",[
            claim("Linha da tabela", " · ".join(f"{head}: {value}" if head else value
                  for head,value in zip(row["headers"],row["cells"])), [row])
            if row["headers"] and len(row["headers"])==len(row["cells"])
            else claim("Linha da tabela",row["text"],[row])
            for row in matched[:5]
        ])
    if not distinctive and (len(table)==1 or "tabela" in question_terms):
        return result("answered",[claim("Linha da tabela",row["text"],[row]) for row in table[:10]],
                      "Há outras linhas na tabela." if len(table)>10 else "")
    if not distinctive:
        return result("partial",[claim("Linha da tabela",row["text"],[row]) for row in table[:4]],
                      "Indique de qual plano, item ou faixa você quer saber o valor.","table")
    return None


def question_answer(doc, question):
    q=fold(question)
    qterms=terms(question)
    items=relevant_blocks(doc)
    if LEGAL_VALIDITY.search(q):
        return result("insufficient",missing="A leitura deste arquivo identifica o que foi escrito. Para avaliar validade ou efeitos jurídicos, faltam a base normativa pertinente e os fatos do caso.",next_step="legal")
    explicit_annex=ANNEX.search(q)
    absent=absent_annexes(doc)
    if explicit_annex:
        key=explicit_annex[1]
        if key in absent:
            return result("partial",[claim("Referência no documento",absent[key]["text"],[absent[key]])],
                          f"O Anexo {key.upper()} é mencionado, mas seu conteúdo não foi encontrado no arquivo analisado.","annex")
        if key not in doc["annexes"]:
            return result("insufficient",missing=f"Não encontrei referência nem conteúdo do Anexo {key.upper()} neste arquivo.",next_step="annex")
        contents=[item for item in items if item.get("annex")==key]
        if contents:
            requested=qterms-{"anexo",key}
            matching=[item for item in contents if requested & terms(item["text"])]
            groups=group_passages(matching or contents)
            return result("passages",[passage_claim(f"Anexo {key.upper()}",group) for group in groups],
                          "Confira o conteúdo recuperado do anexo.")
        return result("partial",missing=f"O título do Anexo {key.upper()} foi localizado. Seu conteúdo legível não apareceu na extração.",next_step="annex")
    named=CLAUSE_QUERY.search(q)
    if named:
        matches=[item for item in doc["blocks"] if item.get("clause")==named[1]]
        if matches:
            return result("answered",[passage_claim(f"Cláusula {named[1]}",group) for group in group_passages(matches)])
        return result("insufficient",missing=f"A cláusula {named[1]} não foi localizada no documento.")
    # Prioritize the main intent when a clause contains terms associated with several categories.
    priority=("multa","rescisao","reajuste","atendimento","vigencia","sigilo","foro","valores","obrigacoes","partes")
    selected=[key for key in priority if PATTERNS[key].search(q)]
    if "multa" in selected and "rescisao" in selected:
        candidates=group_passages(category_candidates("rescisao",items), max_groups=12)
        matching=[group for group in candidates if any(PATTERNS["multa"].search(fold(item["text"])) for item in group)]
        if matching:
            return result("passages",[passage_claim("Multa e rescisão",group) for group in matching[:3]],
                          "Confira em quais condições a multa aparece nos trechos recuperados.")
        return result("insufficient",missing="Não encontrei uma passagem que estabeleça multa de rescisão no arquivo analisado.")
    if selected and selected[0] in {"valores","atendimento"}:
        key=selected[0]
        lookup=table_answer(items,qterms) if (key=="valores" and
                not re.search(r"\b(?:pagamento|vence|vencimento|venc\w*|data|dia)\b",q)) else None
        if lookup:
            return lookup
        if key=="valores" and qterms-GENERIC_TABLE and qterms & {"plano","faixa","item"}:
            return result("insufficient",missing="O plano, item ou faixa informado não foi localizado nas linhas extraídas da tabela.",next_step="table")
        if key=="atendimento" and absent:
            referenced=[(k,item) for k,item in absent.items() if item in category_candidates(key,items)]
            if referenced:
                names=", ".join(f"Anexo {k.upper()}" for k,_ in referenced)
                return result("partial",[claim("Prazo remetido a anexo",item["text"],[item]) for _,item in referenced],
                              f"Falta o conteúdo do {names} para indicar o prazo de atendimento.","annex")
    if selected:
        key=selected[0]
        matches=category_candidates(key,items)
        if matches:
            title=CATEGORIES[key][0]
            relevant_names={item.get("section") for item in matches if item.get("clause")}
            if relevant_names:
                matches=[item for item in items if item.get("section") in relevant_names]
            groups=group_passages(matches)
            return result("answered",[passage_claim(title,group) for group in groups])
        return result("insufficient",missing=f"Não encontrei, no arquivo analisado, uma cláusula que responda sobre {CATEGORIES[key][0].lower()}.")
    if not qterms:
        return result("insufficient",missing="Informe a cláusula, o assunto ou o dado que deseja localizar.")
    item_terms=[terms(item["text"]) for item in items]
    frequency=Counter(term for group in item_terms for term in group)
    scores=[]
    for item, keywords in zip(items,item_terms):
        common=keywords & qterms
        if common:
            strength=sum(log(1+(len(items)-frequency[t]+.5)/(frequency[t]+.5)) for t in common)
            strength/=1+.025*len(keywords)
            scores.append((strength,len(common),item))
    ranked=sorted(scores,key=lambda entry:(-entry[0],-entry[1]))
    if ranked and (ranked[0][1]>=2 or (len(qterms)==1 and ranked[0][0]>1)):
        return result("passages",[claim("Trecho relacionado",item["text"],[item]) for _,_,item in ranked[:3]],
                      "Confira os trechos recuperados para determinar se respondem à pergunta.")
    return result("insufficient",missing="Não encontrei, no documento enviado, uma passagem que sustente a resposta.")


def review(doc):
    items=relevant_blocks(doc)
    fields=[]
    for key,(title,_) in CATEGORIES.items():
        matches=category_candidates(key,items,strict=True)
        if not matches:
            matches=[item for item in category_candidates(key,items) if not item.get("clause") and item["kind"]!="table"]
        groups=group_passages(matches,max_groups=2)
        fields.append({"title":title,"findings":[passage_claim(title,group) for group in groups]})
    tables=[claim("Linha da tabela",i["text"],[i]) for i in items if i["kind"]=="table"][:16]
    missing=[{"title":f"Anexo {key.upper()}","sources":[evidence(item)]} for key,item in absent_annexes(doc).items()]
    return {"fields":fields,"tables":tables,"missing_annexes":missing}


def comparable(doc):
    groups=defaultdict(list)
    for item in doc["blocks"]:
        if item["kind"]=="table" and item.get("cells") and not item.get("table_header"):
            key=("table",fold(item["cells"][0]))
        elif item.get("clause"):
            key=("clause",item["clause"])
        else:
            continue
        groups[key].append(item)
    return groups


def compare(a,b):
    before,after=comparable(a),comparable(b)
    changes=[]
    for kind,key in dict.fromkeys([*before,*after]):
        left=before.get((kind,key),[])
        right=after.get((kind,key),[])
        old=" ".join(item["text"] for item in left)
        new=" ".join(item["text"] for item in right)
        if fold(old)==fold(new):
            continue
        title=f"Cláusula {key}" if kind=="clause" else (right or left)[0]["cells"][0]
        changes.append({"title":title,"change":"Alterada" if left and right else "Adicionada" if right else "Removida",
                        "before":{"text":old,"sources":[evidence(i,"before") for i in left[:8]]},
                        "after":{"text":new,"sources":[evidence(i,"after") for i in right[:8]]}})
    return {"changes":changes[:40],"comparable":bool(before or after),
            "limited":len(changes)>40,"matched_units":sum(key in after for key in before)}
