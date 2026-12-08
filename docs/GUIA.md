# Lastro

Assistente conversacional local de pesquisa jurídica brasileira para revisão profissional. A versão atual indexa 510 trechos de legislação penal, tributária e civil e julgados selecionados do STJ. O primeiro recorte cobre reincidência na dosimetria, do conceito e do prazo depurador à segunda fase, à dupla valoração, à fração de agravamento e à compensação da confissão. A demonstração compara dois julgados reais a partir de uma pergunta fictícia. O acervo inclui a definição de furto e a forma qualificada para animais domésticos ou de produção no art. 155, além de um recorte sobre partilha no divórcio.

## Rodar sem baixar modelo

O aplicativo requer Python 3.11 ou posterior e um navegador recente.

```bash
python3 scripts/ingest.py
python3 app.py
```

Abra [Lastro no navegador](http://127.0.0.1:8000/) e clique em **Explorar caso**. A demonstração guia a leitura da tese, a conferência de uma citação e a comparação dos dois julgados. Cada fonte exibe o trecho, a data e o link oficial. Ao final, **Fazer uma pesquisa** leva ao campo de busca. Busque `art. 64` ou escolha uma pergunta de exemplo. Os filtros de tribunal, tipo e data valem na próxima pesquisa.

## O que explorar

Pergunte **penas por fraude fiscal** e depois **e a multa?** na caixa de continuação. A busca acrescenta o contexto anterior somente quando a nova pergunta é uma continuação. **Nova conversa** limpa o histórico da aba. O caderno conserva as fichas salvas.

- **Analisar pergunta** gera uma síntese com citações. **Buscar fontes** abre uma lista de trechos recuperados. Em **Filtros**, escolha tribunal, tipo, intervalo de datas, data do fato e método de ranking.
- **Explorar caso** abre cinco cenários locais. Compare julgados, leia os trechos de ementa e voto, confira o furto de ovelha, continue a conversa sobre fraude fiscal e veja a diferença entre uma resposta parcial sobre progressão de regime e uma lacuna do acervo.
- **Histórico do art. 155** abre duas redações do § 6º e as respectivas vigências. Ao perguntar pela pena sem informar a data, o aplicativo entrega a regra geral e oferece um campo para completar a consulta.
- **Bastidores da consulta** mostra a pergunta original, termos auxiliares, filtros, ranking, motor efetivo, citações rejeitadas e latências.
- **Revisar sustentação** registra a avaliação do usuário sobre cada afirmação. **Caderno** salva pesquisas, trechos e anotações no navegador e exporta uma ficha em Markdown com links oficiais.
- **Partilha no divórcio** distingue a inclusão de um bem omitido da discussão de um acordo assinado com erro essencial. O recorte consulta o Código Civil, o CPC e dois julgados do STJ. Para situações concretas, pede dados do acordo, do regime de bens e da cronologia.
- **Como avançar** aparece diante de uma resposta parcial ou sem evidência suficiente. As ações ajudam a completar a pergunta, repetir a busca com menos filtros ou consultar os temas cobertos. Em **Documentos**, a ação pode abrir a revisão, a versão completa ou o anexo citado.

## Analisar documentos e contratos

Abra [Documentos](http://127.0.0.1:8000/documentos) e selecione **Testar contrato fictício**. Pergunte pelo aviso prévio, pelo preço do plano Essencial ou pelo prazo de atendimento. Abra uma citação para conferir o trecho na página. Em **Comparar versões**, escolha a versão fictícia revisada para ver o que mudou e abrir a fonte de cada lado. **Testar digitalizado** aciona o OCR local se os pesos já estiverem disponíveis.

O ambiente documental foi testado no macOS Apple Silicon com Python 3.12. Instale as dependências e baixe os pesos uma vez para habilitar Docling, TableFormer e PaddleOCR.

```bash
python3.12 -m venv .venv-documents
.venv-documents/bin/python -m pip install -r requirements-documents.txt
.venv-documents/bin/python -m scripts.download_document_models
HF_HUB_OFFLINE=1 .venv-documents/bin/python app.py
```

Para experimentar PDF pesquisável e DOCX sem baixar pesos, instale apenas `pdfplumber`, `pypdfium2` e `python-docx` no ambiente documental. O módulo aceita até 8 MB e 30 páginas por PDF. No DOCX, as citações indicam seção ou linha de tabela. Perguntas, revisão de cláusulas e comparação rodam localmente sem LLM. Arquivos ficam em memória e expiram após 30 minutos de inatividade. O caderno permanece na aba até encerrar a sessão ou recarregar. Exporte as fichas que quiser guardar.

Veja [como funciona o pipeline, a origem dos modelos e os resultados](documentos.md).

## Rodar com Ollama

Inicie o Ollama e disponibilize um modelo local. O baseline final foi executado no Apple M4 de 24 GB com `qwen2.5:3b`, distribuído sob a licença de pesquisa da Qwen. [Modelo e licença](https://ollama.com/library/qwen2.5:3b).

```bash
ollama list
# Se o modelo ainda não estiver instalado:
ollama pull qwen2.5:3b
python3 app.py
```

O modo **Automático** usa o Ollama em consultas abertas com evidência localizada. As respostas curadas e a consulta exata a dispositivos usam o acervo diretamente. Se a geração falhar, o Lastro pode mostrar o trecho recuperado. **Acervo local** busca e cita sem depender do Ollama. O seletor também oferece **Ollama** para solicitar o gerador quando aplicável. O Ollama recebe os trechos recuperados, devolve afirmações com IDs e o backend confere as referências no catálogo. A interface sinaliza a revisão jurídica das afirmações geradas. Se a geração não trouxer afirmações verificáveis, a interface identifica a síntese do recorte local quando houver uma disponível.

`OLLAMA_MODEL` altera o modelo selecionado. `OLLAMA_URL` permite apontar para outro serviço. O padrão é `http://127.0.0.1:11434`. O servidor Lastro escuta em loopback por padrão. As perguntas são processadas em memória e o aplicativo não inclui telemetria.

## Reproduzir a avaliação

```bash
python3 -m scripts.evaluate
python3 -m scripts.evaluate --ollama
python3 -m scripts.evaluate_conversation
python3 -m scripts.evaluate_conversation --mode auto
```

O primeiro comando executa a regressão de 24 consultas e compara quatro estratégias de ranking. O segundo executa sete pesquisas com o motor Ollama selecionado, das quais cinco passam pelo modelo. A consulta exata e a pergunta fora do recorte usam a rota determinística. Os dois últimos comandos medem 20 consultas livres e turnos de conversa no acervo e na rota automática. Os relatórios são gravados em `runs/` por padrão. A latência da busca é do processo Python. A do Ollama inclui a chamada local e a geração.

A validação da interface usa o Chrome instalado e Playwright opcional. Com o Lastro em execução:

```bash
npm install --prefix /tmp/lastro-browser playwright-core
PLAYWRIGHT_MODULE=/tmp/lastro-browser/node_modules/playwright-core node scripts/check_browser.cjs
```

`CHROME_PATH` e `LASTRO_URL` permitem definir outro executável e URL.

### Ajuste LoRA em Apple Silicon

O experimento usa MLX-LM, Python 3.14 e acesso ao Metal. Fixe as versões do ambiente com `requirements-mlx.txt`. O download de aproximadamente 830 MiB ocorre somente nesta etapa.

```bash
python3.14 -m venv .venv-mlx
.venv-mlx/bin/pip install -r requirements-mlx.txt
HF_HOME="$PWD/runs/hf-cache" HF_HUB_DISABLE_XET=1 .venv-mlx/bin/python -m scripts.fetch_model
sh scripts/train_lora.sh
.venv-mlx/bin/python -m scripts.compare_lora
```

O primeiro treino usa o Qwen2.5-1.5B-Instruct em 4 bits, rank 8 e 36 passos. A comparação usa a mesma revisão do modelo, o mesmo prompt e os mesmos trechos em ambos os braços. Os relatos brutos e o adaptador estão em [docs/results](results/). Para repetir a comparação com o adaptador entregue, acrescente `--adapter docs/results/adapter` ao último comando.

### Segundo experimento LoRA

A segunda rodada usa o mesmo Qwen em 4 bits, 13 exemplos respondíveis e 13 de evidência insuficiente, IDs curtos de fonte e 52 passos. O teste repete as oito perguntas retidas do primeiro experimento. Base e adaptador recebem exatamente os mesmos prompts dentro de cada rodada.

```bash
sh scripts/train_lora_v2.sh
.venv-mlx/bin/python -m scripts.compare_lora --short-ids \
  --contexts runs/training-v2/frozen.json --adapter runs/adapter-v2 \
  --out runs/comparison-v2.json
```

O [adaptador da segunda rodada](results/adapter-v2/) permanece disponível como artefato experimental. Consulte o [relatório](evaluation.md) para ver o efeito sobre a cobertura.

### Lastro Bench 20K e comparação de busca

```bash
python3 -m scripts.build_bench
python3 -m scripts.package_hf
ollama pull bge-m3
python3 -m scripts.evaluate_dense
```

O gerador reproduz 20.000 casos sintéticos em `runs/lastro-bench`. Cada divisão tem um JSONL de pesquisa com os IDs dos trechos e um JSONL de mensagens para o MLX. São 16.000 casos de treino, 2.000 de validação e 2.000 de teste. A auditoria verifica perguntas idênticas, contexto documental e repetição literal entre divisões. Os **29 casos autorais de busca** ficam em [bench-review.json](../data/bench-review.json).

A opção **Comparar busca** da demonstração de fraude fiscal abre cinco resultados salvos de BM25 e da fusão BGE-M3 com a busca reordenada do Lastro. O relatório compara seis estratégias. O servidor local mantém como padrão a busca reordenada sem dependência de embeddings. O pacote `runs/huggingface` contém o dataset com referências e o Docker Space offline em pastas prontas para publicação.

### Fine-tuning com a divisão Lastro Bench

Com o ambiente MLX e o Qwen já preparados conforme a seção anterior:

```bash
sh scripts/train_bench_lora.sh
.venv-mlx/bin/python -m scripts.evaluate_bench_lora
```

A execução inicial usou 128 passos e batch 2 sobre a divisão de treino. O teste publicado usa 16 exemplos sintéticos retidos, com prompts idênticos para o Qwen base e o ajustado. `LASTRO_LORA_ITERS` controla a duração do treino. O [adaptador experimental](results/adapter-bench/) é carregado na comparação MLX. Consulte as métricas e os erros ainda observados no [relatório](evaluation.md#lastro-bench-20k).

### Auditar a origem dos dados

O [manifesto](../data/manifest.json) registra as revisões, as licenças declaradas, a finalidade e o hash do shard selecionado. O [catálogo](../data/sources.json) registra as URLs oficiais, os identificadores e a localização dos trechos. Consulte [dados e arquitetura](architecture.md) para os comandos de verificação com os arquivos upstream.

## Trabalho executado

- Buscador ativo treinado em 869 perguntas do Legal BR SFT, rotuladas por artigo e conferidas com o texto oficial. A redação de consultas abertas usa o Qwen no Ollama a partir das fontes recuperadas. Os adaptadores geradores LoRA permanecem experimentais.

- Ingestão offline de 510 trechos públicos da Câmara, Planalto, STJ e RepoJus. Índice híbrido, busca exata por artigo, filtros e interface responsiva com citações navegáveis.
- Demonstração offline, busca com motor local e teste de ponta a ponta em Chrome no desktop e em tela móvel emulada.
- Baseline RAG executado via Ollama. Treino LoRA executado no Metal e comparação com Qwen base em oito situações retidas.
- Benchmark próprio de 20.000 casos sintéticos, avaliação externa tributária, comparação com BGE-M3 e experimento LoRA no conjunto de treino.
- Auditoria de Legal BR SFT e seleção de itens do LegalBench.BR. Dezoito exemplos próprios entraram no ajuste. Os exemplos candidatos de Legal BR SFT pertenciam ao diploma retido para teste.

Consulte [resultados e limitações](evaluation.md) e o [contrato de dados e arquitetura](architecture.md).
