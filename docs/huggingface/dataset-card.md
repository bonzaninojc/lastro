---
pretty_name: Lastro Bench 20K
language:
- pt
task_categories:
- question-answering
- text-retrieval
configs:
- config_name: default
  data_files:
    - split: train
      path: data/benchmark-train.jsonl
    - split: validation
      path: data/benchmark-valid.jsonl
    - split: test
      path: data/benchmark-test.jsonl
---

# Lastro Bench 20K

Corpus sintético de pesquisa penal em português brasileiro. Tem 16.000 exemplos de treino, 2.000 de validação e 2.000 de teste. Cada linha identifica a pergunta, os trechos oferecidos ao assistente, a evidência esperada e a informação que falta quando o contexto é insuficiente.

As linhas positivas usam transcrição do início do dispositivo como resposta de referência. As negativas incluem perguntas sobre fatos ausentes do material e contextos com uma fonte semelhante. As reformulações compartilham os mesmos alvos legais. O arquivo `audit.json` informa quantos documentos e respostas positivas distintas existem por divisão.

O arquivo `sources.jsonl` relaciona os IDs aos trechos, metadados, offsets e URLs oficiais. O manifesto documenta as fontes, incluindo as atribuições de dados reutilizados. As partições foram formadas por dispositivo legal, processo ou documento de origem, com verificação de perguntas normalizadas e trechos iguais entre as divisões.

As perguntas foram geradas por padrões e não receberam revisão jurídica individual. Use a avaliação de consultas autorais separadamente para medir comportamento em conversa, casos ambíguos, vigência e qualidade jurídica da resposta.
