# Documentos no Lastro

O módulo permite revisar contratos e pesquisar passagens em PDF e DOCX. Use **Testar contrato fictício** em [Documentos](http://127.0.0.1:8000/documentos). A demonstração inclui um aviso prévio de 30 dias, uma tabela de preços na segunda página e uma referência ao Anexo II sem o conteúdo do anexo. A versão revisada altera o aviso para 60 dias e o valor do plano Essencial de R$ 1.200,00 para R$ 1.450,00.

## Pipeline

1. O leitor extrai o texto e as coordenadas por página. O Docling Heron reconhece a estrutura do PDF e o TableFormer associa as células às linhas. O pdfplumber fornece a extração de referência e cobre páginas em que o resultado do Docling fica incompleto.
2. Para páginas sem texto nativo suficiente, o PDFium renderiza a imagem e o PaddleOCR PP-OCRv5 detecta linhas e reconhece caracteres latinos. A interface mostra o método e a confiança de OCR do trecho. Linhas com células alinhadas em geometria repetida podem ser recuperadas como tabela.
3. No DOCX, o leitor preserva a ordem dos parágrafos e tabelas e agrupa o conteúdo por cláusula ou seção. A paginação depende do editor, por isso a citação usa seção ou linha.
4. O mecanismo local consulta cláusulas numeradas, categorias contratuais e linhas de tabelas. Uma busca lexical retorna passagens relacionadas quando a correspondência é mais fraca. A ausência de um anexo citado gera um resultado parcial. Cada citação reutiliza o texto extraído e o identificador do bloco. Ao abri-la, o PDF é renderizado e a coordenada é sobreposta à página.
5. A comparação alinha cláusulas pelo número e linhas de tabela pelo primeiro campo, mostra adições, remoções e alterações e permite abrir o trecho de cada versão. Cláusulas renumeradas e tabelas com rótulos repetidos exigem revisão, assim como PDFs com rotação, ruído ou tabelas complexas.

O upload é local. O servidor mantém os documentos e índices em memória durante a sessão. O caderno fica na aba e pode ser exportado em Markdown. O upload fica desabilitado no modo da demonstração pública.

## Origem e uso

| Fonte | Versão | Licença ou condição declarada | Uso no Lastro |
| --- | --- | --- | --- |
| [Docling Layout Heron](https://huggingface.co/docling-project/docling-layout-heron/tree/8f39ad3c0b4c58e9c2d2c84a38465abf757272d8) | `8f39ad3` | Apache 2.0 | Detecção da estrutura do PDF |
| [Docling Models / TableFormer](https://huggingface.co/docling-project/docling-models/tree/fc0f2d45e2218ea24bce5045f58a389aed16dc23) | `fc0f2d4` | O card lista CDLA-Permissive-2.0 e Apache 2.0 | Extração de células e linhas |
| [PaddleOCR detector](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_det/tree/0d63e78e2b680928f6b1747d76a08db6e645efb7) e [reconhecedor latino](https://huggingface.co/PaddlePaddle/latin_PP-OCRv5_mobile_rec/tree/ab2cd5cc5fa6309be2e5acdfe66eca2c2c127d57) | `0d63e78` e `ab2cd5c` | Apache 2.0 | OCR local em documentos digitalizados |
| [CUAD](https://huggingface.co/datasets/theatticusproject/cuad) | v1 | CC BY 4.0 | Referência para a ficha de revisão. O Lastro usa categorias próprias em português, como vigência, renovação e rescisão. |
| [OmniDocBench](https://huggingface.co/datasets/opendatalab/OmniDocBench/tree/aa1ee96d106dbe53d0ae59474d75c6e6d9b53fec) | `aa1ee96` | Uso em pesquisa, com restrição comercial declarada no card | Três páginas de avaliação externa. Imagens e anotações baixadas para `runs/`. |
| [Contratos fictícios](../data/documentos/) | Versões 1 e 2 | Material original da demonstração. O projeto não declara licença específica para os arquivos. | Perguntas, citações, tabelas, lacunas e comparação em português |

O módulo usa modelos pré-treinados para extração. A ficha e o mecanismo de perguntas foram implementados com regras em português. A avaliação do conteúdo de um contrato continua dependente da leitura do arquivo e, para questões de validade jurídica, dos fatos e da base normativa pertinente.

## Reproduzir

```bash
# Contrato fictício em PDF pesquisável, PDF digitalizado, DOCX e versão revisada
.venv-documents/bin/python -m scripts.make_document_fixtures

# Testes do contrato e amostra externa (com rede no primeiro download)
.venv-documents/bin/python -m scripts.evaluate_documents --omnidocbench --download

# Validação do navegador com o servidor local na porta 8000
# Requer Node, Chrome e playwright-core. CHROME_PATH e PLAYWRIGHT_MODULE são opcionais.
node scripts/check_documents.cjs
```

O programa de avaliação grava um JSON em `runs/documents-evaluation.json`. A [execução de referência](results/documentos.json) registra os métodos realmente usados, os casos e as métricas por página do OmniDocBench.

## Resultado

Os 24 casos do contrato fictício passaram, com oito perguntas em cada formato. O teste confere o estado da resposta, a presença do valor ou trecho esperado e a referência ao bloco original. Nos PDFs, também verifica a página e a presença de coordenadas. A revisão identificou o Anexo II ausente nos três formatos. A comparação alinhou 10 unidades e exibiu as duas alterações esperadas. O teste de navegador passou no desktop e em uma tela emulada de 390 × 844, incluindo destaque, exportação e devolução de foco ao fechar a citação.

Nas três páginas em inglês do OmniDocBench, o OCR encontrou texto em 14 de 14 regiões elegíveis. A taxa de erro de caracteres variou de 0,33% a 1,23%. O cálculo associa cada linha de OCR ao bloco de referência por coordenadas e exclui regiões não textuais, fórmulas e fragmentos muito curtos. Essa medição cobre reconhecimento dentro de regiões anotadas. A amostra é pequena e não mede ordem global de leitura, qualidade de tabelas nem desempenho em contratos brasileiros reais.
