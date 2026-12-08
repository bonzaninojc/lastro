<p align="center">
  <a href="docs/media/lastro-apresentacao-v4-horizontal.mp4">
    <img src="docs/media/lastro-apresentacao-capa.jpg" alt="Lastro: da pergunta à fonte" width="820">
  </a>
  <br>
  <sub>▶ Clique na imagem para ver o vídeo de apresentação (2 min, legendas em <code>docs/media</code>)</sub>
</p>

# Lastro

**Assistente local de pesquisa jurídica brasileira com citações verificáveis.**
Cada afirmação que aparece na tela aponta para um trecho oficial (lei, súmula, ementa ou voto do STJ), e o backend confere letra por letra que a citação existe no acervo antes de mostrar a resposta. Quando não há evidência suficiente, o Lastro se abstém em vez de inventar.

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Ollama](https://img.shields.io/badge/LLM-Ollama%20%C2%B7%20Qwen2.5-000000)
![MLX](https://img.shields.io/badge/Fine--tuning-LoRA%20%C2%B7%20MLX-8A2BE2)
![RAG](https://img.shields.io/badge/RAG-h%C3%ADbrido%20%2B%20reranking-2E7D32)
![Offline](https://img.shields.io/badge/100%25-local%20%C2%B7%20sem%20telemetria-555)

---

## Por que este projeto existe

Em pesquisa jurídica, uma resposta plausível sem fonte é pior do que nenhuma resposta. O Lastro foi construído em torno de uma pergunta de engenharia: **como fazer um LLM pequeno, rodando num notebook, responder só o que consegue provar?**

A resposta foi tratar o modelo como redator, não como fonte:

1. a **busca** encontra os trechos (BM25 + conceitos + buscador supervisionado + reordenação);
2. o **LLM** recebe apenas esses trechos e devolve JSON com afirmações e IDs de evidência;
3. o **validador** troca cada ID pelo trecho original e rejeita a afirmação se a citação estiver ausente, adulterada ou fora do contexto;
4. a **interface** mostra a fonte, a data e o link oficial de cada citação, e o profissional revisa.

## Destaques técnicos

| Área | O que foi feito |
| --- | --- |
| **Recuperação** | Índice híbrido (BM25 com normalização de diacríticos + vetor de conceitos do domínio + RRF), busca exata por artigo (`art. 64` ≠ `art. 640`), filtros por tribunal, tipo e data e uma etapa de reordenação. |
| **Buscador treinado** | Centróides TF-IDF supervisionados em **869 perguntas** do Legal BR SFT (211 artigos, rótulos conferidos no texto oficial, 562 duplicatas removidas). |
| **Geração com garantia** | Qwen2.5 via Ollama com saída estruturada; validação literal de cada citação com offsets e SHA-256 do snapshot. |
| **Vigência temporal** | Intervalos de vigência por redação (ex.: art. 155 § 6º); a "data do fato" escolhe a regra aplicável. |
| **Fine-tuning** | Três rodadas de **LoRA com MLX** no Apple M4 (Qwen2.5-1.5B 4-bit), com prompts idênticos verificados por hash entre base e ajustado. |
| **Benchmark próprio** | **Lastro Bench 20K**: 20.000 casos sintéticos reprodutíveis, divididos por dispositivo/processo para evitar vazamento entre treino e teste, com auditoria de contaminação. |
| **Documentos** | Módulo de contratos em PDF/DOCX com Docling, TableFormer e PaddleOCR locais: perguntas com citação por página e coordenada e comparação entre versões. |
| **Proveniência** | Manifesto com revisão, licença e hash de cada fonte upstream (Câmara, Planalto, STJ, RepoJus, Hugging Face). |

## Resultados

> Todas as métricas abaixo vêm de execuções reais registradas em [`docs/results`](docs/results/), com amostras pequenas e declaradas. O relatório completo, incluindo os experimentos que **não** funcionaram, está em [`docs/evaluation.md`](docs/evaluation.md).

**Busca (29 consultas autorais, 26 com fonte esperada)**

| Ranking | Recall@5 | nDCG@5 | Latência mediana |
|---|---:|---:|---:|
| BM25 | 55,77% | 0,414 | 0,97 ms |
| BGE-M3 (denso) | 79,49% | 0,677 | 30,72 ms |
| BGE-M3 + reordenação | 96,15% | 0,890 | 35,41 ms |
| **Reordenação do Lastro (padrão)** | **100,00%** | **0,901** | **4,47 ms** |

A busca reordenada virou o padrão porque superou os embeddings densos nesta amostra com **7× menos latência** e sem dependência de modelo.

**Buscador supervisionado** (305 perguntas retidas): **72,8% recall@1** e **87,2% recall@5**.

**Regressão ponta a ponta**: 24/24 estados esperados (resposta completa, parcial ou abstenção) e 20/20 consultas e continuações no teste conversacional.

**Fine-tuning LoRA no Lastro Bench** (16 exemplos retidos, metade exigindo abstenção)

| Métrica | Qwen base | Qwen + LoRA |
|---|---:|---:|
| JSON com campos esperados | 2/16 | **16/16** |
| Fonte esperada entre as citações | 1/8 | **6/8** |
| Abstenção correta com contexto insuficiente | 0/8 | **6/8** |

**O que aprendi com isso:** as duas primeiras rodadas de LoRA melhoraram o formato, mas deixaram o modelo "covarde" (abstinha até quando podia responder). Só o benchmark maior equilibrou cobertura e abstenção. Os adaptadores continuam **experimentais e fora da rota de produção**, e o relatório explica por quê.

## Arquitetura

```mermaid
flowchart LR
  A["Fontes oficiais<br/>Câmara · Planalto · STJ · RepoJus"] --> B["Ingestão determinística<br/>IDs, offsets, SHA-256"]
  B --> C[("Índice local")]
  Q["Pergunta + contexto<br/>+ filtros + data do fato"] --> D["BM25 · conceitos ·<br/>buscador treinado · RRF"]
  C --> D
  D --> R["Reordenação"]
  R --> E{"Rota"}
  E -->|"artigo exato / fora do recorte"| G["Síntese determinística"]
  E -->|"consulta aberta"| O["Ollama (Qwen2.5)<br/>JSON + IDs de evidência"]
  O --> V["Validação literal<br/>das citações"]
  G --> V
  V --> UI["Resposta · painel de fontes ·<br/>bastidores · caderno"]
  C --> T["Bench 20K · LoRA (MLX) ·<br/>avaliação com contextos congelados"]
```

Mais detalhes em [`docs/architecture.md`](docs/architecture.md).

## Rodar em 1 minuto (sem baixar modelo)

```bash
python3 scripts/ingest.py
python3 app.py
# abra http://127.0.0.1:8000 e clique em "Explorar caso"
```

Com LLM local:

```bash
ollama pull qwen2.5:3b
python3 app.py          # modo "Automático" usa o Ollama em consultas abertas
```

Reproduzir a avaliação:

```bash
python3 -m scripts.evaluate                 # regressão de 24 consultas e 4 rankings
python3 -m scripts.evaluate --ollama        # rota com LLM
python3 -m scripts.evaluate_dense           # comparação com BGE-M3 (requer: ollama pull bge-m3)
```

O guia completo (módulo de documentos, treino LoRA com MLX, geração do Bench 20K e auditoria das fontes) está em [`docs/GUIA.md`](docs/GUIA.md).

## Decisões de engenharia

- **O LLM não é fonte de verdade.** Ele só pode citar IDs que recebeu, e o backend confere cada citação contra o snapshot. Uma referência válida ainda pode trazer uma inferência fraca, por isso a interface pede revisão humana.
- **Abster-se é uma resposta válida.** "Evidência insuficiente" é um estado de primeira classe, medido na avaliação como qualquer outro.
- **Medir antes de adotar.** Embeddings densos, o modelo de código de 14B e o LoRA foram testados e **não** entraram no padrão porque os números não justificaram.
- **Local e auditável.** Nada sai da máquina: sem telemetria, servidor em loopback e cada fonte com hash e licença declarada.

## Limitações

- O acervo é um recorte (510 trechos, foco em reincidência na dosimetria, furto, fraude fiscal e partilha). Fora dele, o Lastro deve se abster.
- As amostras de avaliação são pequenas, e o 100% de recall vale só para esse conjunto de regressão.
- A revisão jurídica individual das 20.000 linhas do benchmark está pendente.
- Ferramenta de apoio à pesquisa. **Não substitui a análise de um profissional do Direito.**

## Stack

Python · Ollama (Qwen2.5 3B/1.5B, BGE-M3) · MLX-LM (LoRA no Apple Silicon) · Docling · TableFormer · PaddleOCR · pdfplumber · JavaScript sem framework · Playwright (testes de navegador)

---

<details>
<summary><b>English summary</b></summary>

**Lastro** is a fully local Brazilian legal-research assistant that only says what it can cite. A hybrid retriever (BM25 + domain concepts + a supervised retriever + reranking) feeds a small Qwen2.5 model via Ollama, which must return structured claims with evidence IDs. The backend verifies every citation literally against a hashed snapshot and rejects anything unsupported, and abstaining is a first-class, measured outcome. The project includes a 20K-case synthetic benchmark with leakage audits, three LoRA fine-tuning rounds on Apple Silicon (MLX) with honest negative results, a dense-retrieval comparison (BGE-M3), and a PDF/DOCX contract module with local OCR. Default reranked retrieval reached 100% Recall@5 / 0.90 nDCG@5 on the regression set at 4.5 ms, beating dense embeddings at 7× lower latency.
</details>

**Autor:** Julio Cesar Bonzanino
