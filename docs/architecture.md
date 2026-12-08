# Arquitetura

```mermaid
flowchart LR
  A["Recorte oficial e seleção RepoJus"] --> B["Ingestão de trechos e metadados"]
  B --> C["Índice local com offsets e SHA-256"]
  Q["Pergunta, contexto e filtros"] --> D["BM25, conceitos e buscador supervisionado"]
  C --> D
  D --> E["Recorte local ou Ollama"]
  E --> F["Validação literal e de referências"]
  F --> G["Resposta e painel de fontes"]
  C --> H["Treino e avaliação com contextos fixos"]
```

## Dados e busca

`data/sources.json` mantém os trechos transcritos das fontes oficiais e o recorte selecionado do RepoJus. O importador da v0.3 processa a página oficial da Câmara em `data/codigo-penal.json`. A Lei 8.137/1990 e o precedente tributário estão em `data/legislacao-especial.json`. Quando a fonte mais recente só está disponível como texto consolidado, a interface exibe a data da versão e a pesquisa histórica pode ficar parcial. A ingestão determinística rejeita IDs repetidos, URL fora da lista de fontes oficiais e julgados sem metadados obrigatórios. O catálogo guarda ementa, tese, súmula, legislação e fragmentos de inteiro teor com tipos próprios. A data indica julgamento ou redação do trecho. Os links levam à publicação oficial. Os offsets identificam posições no recorte local consolidado em caracteres Unicode. A interface destaca o intervalo e exibe o contexto local adjacente quando disponível.

A busca restringe tribunal, tipo e intervalo inclusivo de datas antes de classificar. BM25 com normalização de diacríticos cuida da correspondência textual. A busca semântica usa similaridade de cosseno em um vocabulário explícito de conceitos, com sinônimos do domínio. A fusão por posições recíprocas combina as listas e dá prioridade ao artigo exato, preservando `art. 64` como distinto de `art. 640`. O ranking padrão aplica uma segunda etapa heurística sobre a lista híbrida. Usa termos auxiliares de domínio, pequenas correções no vocabulário de furto de animais e sinais curatoriais para reordenar as fontes. A consulta original permanece no registro. O motor de pesquisa recupera até nove trechos e envia até seis ao Ollama. Consultas compostas apenas pelo número exato do artigo retornam os trechos do dispositivo solicitado. O vocabulário semântico é pequeno e auditável. A v0.3 acrescenta um componente treinado com pares pergunta–artigo do Legal BR SFT. O treino retém perguntas diferentes para medir recuperação no conjunto de artigos conhecidos e exclui artigos escolhidos para regressão externa. O modelo soma centróides TF-IDF supervisionados ao ranking. O treinamento usa perguntas e rótulos de artigo checados no texto oficial. As respostas sintéticas do dataset ficam fora da geração. O peso da predição é limitado pelo ranking e o acervo continua responsável pela evidência.

## Geração e validação

O endpoint `GET /api/demo` devolve a demonstração salva com referências conferidas. `POST /api/research` recebe `question`, `previous` opcional, `mode`, `intent` (`analysis` ou `sources`), `method` e `filters` com `tribunal`, `kind`, `from`, `to` e `fact_date`. A resposta inclui `status`, `claims`, `sources`, `missing`, latências, motor efetivo, indicação de uso da síntese curada e contagem de afirmações rejeitadas. Os estados são `answered`, `partial`, `insufficient`, `sources` e `unavailable`.

O motor local usa sínteses curadas e trechos do Código Penal reconhecidos por rubrica ou pelo buscador treinado. Consultas livres podem disparar geração via Ollama. O contexto da conversa usa uma pergunta anterior quando a continuação não nomeia um assunto novo. O Ollama gera JSON estruturado com a afirmação e IDs numéricos limitados aos trechos recebidos. A rota determinística trata artigos exatos e perguntas sem sinais do tema. Se o modelo concluir sem uma afirmação verificável, o motor recupera a síntese curada quando ela estiver disponível e registra a origem. O backend substitui cada ID pelo trecho do contexto e valida a igualdade literal com a fatia do snapshot. Referência externa ao contexto, ausente ou adulterada rejeita a afirmação. A cobertura da inferência é julgada à parte, por leitura da fonte e da afirmação, na [avaliação](evaluation.md). A experiência local depende da revisão de um profissional para uso jurídico.

O ajuste LoRA é um experimento independente do motor de produção. O objetivo experimental inclui copiar o trecho literal. O teste congela os contextos por IDs do mesmo catálogo para isolar a geração da variação de ranking. O benchmark de busca mede a recuperação sem esse congelamento. O adaptador fica fora da seleção de motores da interface.

## Análise de documentos

O [módulo de documentos](documentos.md) recebe PDF ou DOCX e mantém um índice efêmero de blocos citáveis. O PDF usa extração de texto, estrutura de tabelas e OCR local quando necessário. Perguntas, revisão de cláusulas e comparação consultam os blocos do arquivo, com coordenadas para abrir a evidência no visualizador.

## Cobertura, vigência e revisão

O acervo publica seu mapa em `GET /api/coverage`. As redações do art. 155, § 6º, estão em `GET /api/versions`. O índice usa intervalos semiabertos de vigência. A data do fato separa as redações e o filtro de datas dos documentos continua independente. Sem data, perguntas gerais usam a redação atual. Perguntas sobre a pena de furto de animal recebem a regra geral e solicitam a data antes de indicar a faixa.

O painel identifica a categoria dos julgados. Os Temas 585 e 1172 exibem o status consultado nas fichas oficiais do STJ. O comparador usa campos curados para mostrar o fato decisivo, o fundamento, o resultado e o trecho de cada julgado. O caderno e as avaliações humanas de sustentação usam armazenamento do navegador com exportação em Markdown. Cada avaliação permanece associada à pergunta, ao texto da afirmação e aos IDs das citações.

## Verificar os recortes upstream

A revisão e a licença declarada vêm do [manifesto](../data/manifest.json). A verificação de RepoJus compara o hash do shard, os metadados e a presença literal do trecho na seção da ementa após normalizar as quebras da extração PDF. As datas de julgamento curadas vêm das publicações oficiais e permanecem distintas de publicação ou captura. Para reproduzir o índice e o ranker da v0.3 use o snapshot da Câmara conferido pelo hash no manifesto. Os JSONs processados são distribuídos com o projeto.

```bash
curl -fL 'https://huggingface.co/datasets/andrebadini/repojus/resolve/843022d01aec410de32f06e96d19a9141b7cb0dc/data/v3/p_tribunal=STJ/p_ano=2025/part-00003.parquet' -o /tmp/lastro-stj.parquet
python3 -m venv .venv-data
.venv-data/bin/pip install duckdb==1.5.0
.venv-data/bin/python -m scripts.verify_repojus /tmp/lastro-stj.parquet

curl -fL 'https://huggingface.co/datasets/celsowm/legal_br_sft/resolve/d29092874619fed72c2561ff875189d33624d88b/juridico_sintetico.jsonl' -o /tmp/lastro-sft.jsonl
curl -fL 'https://huggingface.co/datasets/celsowm/legalbench.br/resolve/709e3e853ca4e444e02806941f9ce62885552e43/legalbench.br.json' -o /tmp/lastro-bench.json
python3 -m scripts.audit_datasets /tmp/lastro-sft.jsonl /tmp/lastro-bench.json
```

```bash
curl -fL 'https://www2.camara.leg.br/legin/fed/declei/1940-1949/decreto-lei-2848-7-dezembro-1940-412868-normaatualizada-pe.html' -o /tmp/lastro-cp.html
shasum -a 256 /tmp/lastro-cp.html
python3 -m scripts.import_code /tmp/lastro-cp.html --snapshot 2026-09-23
python3 scripts/ingest.py
python3 -m scripts.train_retriever /tmp/lastro-sft.jsonl
```

## Expansão do acervo e laboratório de busca

`scripts/import_expansion.py` extrai passagens selecionadas de snapshots oficiais da Câmara em `runs/legislacao`. As capturas, hashes e URLs constam no manifesto. O artefato revisado `data/expansion.json` permite reconstruir o índice offline. Cada artigo conserva o diploma, a URL, a data de consulta e a posição da passagem no snapshot. A extração da ampliação contempla dispositivos selecionados, com recortes que podem omitir parágrafos e incisos. A versão de consulta não identifica a vigência histórica.

As consultas por artigo resolvem a sigla ou o número do diploma antes de ordenar os resultados. A síntese do recorte de execução, processo penal e administração tributária vincula afirmações aos trechos de `data/expansion-cases.json`. Em datas anteriores à captura, o módulo explica que falta a redação aplicável.

O benchmark versiona o conteúdo do índice usado na geração. O texto de apoio vem do índice, enquanto os JSONL distribuem os casos por dispositivo e processo. Os casos autorais de recuperação e o conjunto externo tributário têm execução separada da comparação LoRA. A fusão densa roda por comando, usa embeddings locais do Ollama e preserva a busca principal sem dependência de modelo. O Space empacotado em modo demonstração usa a síntese local, inclusive se o cliente solicitar Ollama.
