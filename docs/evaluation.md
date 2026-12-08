# Avaliação do Lastro

Execução em 27/11/2026, Apple M4 com 24 GB, macOS 27.0.1, Python 3.14.8 e Chrome. As perguntas são fictícias. Os resultados correspondem ao recorte de 16 trechos e têm amostra pequena.

## Versão 0.3 · busca aberta e conversa

O índice passou de 20 para 449 trechos com a consolidação oficial da Câmara, recortes dos arts. 1º, 2º e 8º da Lei 8.137/1990 e um julgado tributário do STJ. A regressão anterior passou em 24 de 24 casos com o novo índice. Os resultados estão em [regressão v0.3](results/retrieval-v3.json).

Treinamos o buscador supervisionado em **869 perguntas do Legal BR SFT**, com **211 artigos** rotulados, texto-base conferido contra a abertura do dispositivo oficial e 562 duplicatas removidas. Em 305 perguntas retidas, referentes a artigos vistos no treino, o buscador isolado teve **72,79% de recall@1** e **87,21% de recall@5**. A lista de artigos excluídos do treino está no relatório. O teste isolado mede recuperação, sem inferir ganho de qualidade jurídica nem generalização para diplomas ausentes. [Métricas do componente treinado](results/retriever-v3.json).

Em uma regressão separada de 15 consultas abertas e turnos, os modos acervo e automático passaram em **15/15** para estado esperado, artigos citados e uso do contexto quando aplicável. As perguntas incluem erros de digitação, ameaça em linguagem comum, estelionato, associação criminosa, referência a diploma, troca de assunto e duas lacunas. O modo automático exibiu resposta gerada pelo Ollama em cinco consultas e usou o acervo em duas consultas após a geração. As demais consultaram o acervo diretamente. A avaliação automática confere estado, origem da resposta e IDs de evidência. A conferência semântica segue separada e é auxiliada por revisão humana. [Acervo local](results/conversation-v3.json) · [Modo automático com Ollama](results/ollama-aberto-v3.json).

O navegador verificou a consulta exata `penas por fraude fiscal`, a pergunta complementar `e a multa?`, as referências, o histórico e a limpeza da conversa. A interface preserva os resultados da pesquisa e do caderno. O componente treinado é o recuperador de artigos. A geração usa o Qwen com contexto recuperado, com os experimentos LoRA anteriores fora da rota ativa.

## Versão 0.2 · 28/11/2026

A regressão atual usa 20 trechos e 24 consultas, das quais 18 têm evidência esperada. Inclui a pergunta original da ovelha, uma variação com erros de digitação, o limite de vigência de maio de 2026, um caso de falta de data, um filtro que exclui a lei e um identificador de artigo parecido. As latências incluem a preparação da consulta em cada braço.

| Ranking | Recall@5 | MRR@5 | Mediana da busca |
| --- | ---: | ---: | ---: |
| BM25 | 57,22% | 0,4954 | 0,1248 ms |
| Conceitos | 93,33% | 0,8796 | 0,1233 ms |
| Híbrido | 93,33% | 0,8426 | 0,1231 ms |
| Híbrido reordenado | 98,89% | 0,9074 | 0,1255 ms |

O motor local atingiu **24/24 estados esperados**, com 15 respostas completas, três parciais e seis abstenções. Em nove consultas, o conjunto exato de citações retornado coincidiu com o conjunto esperado. A revisão dos sete casos novos que exibiram texto confirmou que suas 13 afirmações eram sustentadas pelos dispositivos. As outras duas consultas novas se abstiveram diante da ausência de fontes. As métricas se referem à amostra rotulada e às regras de curadoria do recorte. [Regressão e rankings](results/retrieval-v2.json).

No teste atualizado do Ollama, **6/7** estados coincidiram com o esperado. Cinco consultas chamaram o modelo. Uma exibiu uma afirmação gerada e quatro usaram a síntese curada após uma rejeição de citação. A consulta exata de artigo e a pergunta fora do acervo usaram a rota determinística. A mediana das sete consultas foi de **2,27 s**. Esse resultado mostra dependência da curadoria para responder às perguntas testadas. [Execução Ollama da v0.2](results/ollama-v2.json).

### Segunda rodada de LoRA

A rodada treinou 52 passos no Apple M4 com 13 exemplos respondíveis e 13 insuficientes, rank 8 e taxa 0,00005. Os alvos passaram a citar IDs curtos. Processo e diploma permanecem separados entre splits. As oito consultas retidas são as mesmas da primeira rodada. Dentro da segunda rodada, base e ajustado receberam prompts idênticos, verificados por hash.

| Métrica | Base | LoRA 2 |
| --- | ---: | ---: |
| JSON válido com campos obrigatórios | 0/8 | 8/8 |
| Consultas respondíveis com afirmação verificável em JSON válido | 0/6 | 0/6 |
| Abstenções indevidas em consultas respondíveis | 0/6 | 6/6 |
| Abstenções formais nas consultas insuficientes | 0/2 | 2/2 |
| Afirmações verificáveis nas consultas insuficientes | 0/2 | 0/2 |
| Mediana de geração | 736,41 ms | 641,48 ms |

A métrica de abstenção formal exige JSON válido. As saídas inválidas do base ficaram registradas e observou-se uma afirmação sem suporte fora do esquema na pergunta retida sobre o art. 59. O adaptador cumpriu a estrutura e se absteve em todas as consultas, inclusive nas seis em que podia responder com os trechos disponíveis. O ganho de formato veio acompanhado de falha de cobertura. O adaptador segue experimental e fora da interface. [Comparação bruta](results/lora-comparison-v2.json) · [Log de 52 passos](results/lora-training-v2.txt) · [Auditoria dos splits](results/split-audit-v2.json).

O teste de navegador expandido verificou os três cenários, o comparador, a data do fato, os detalhes do ranking e a exportação das notas. Validou também persistência após recarregar, teclado, movimento reduzido e emulação móvel a 390 e 320 px. A seção abaixo preserva os resultados da versão anterior.

## Recuperação e motor sem modelo

Onze das 15 consultas tinham trechos relevantes rotulados. Recall@5 é a fração dos trechos esperados nos cinco primeiros resultados. MRR@5 usa a posição do primeiro trecho relevante. O tempo é a mediana das medianas por consulta, com 40 execuções por consulta. Inclui filtros e ranking em memória.

| Recuperação | Recall@5 médio | MRR@5 | Latência mediana |
| --- | ---: | ---: | ---: |
| BM25 | 93,64% | 0,8106 | 0,0365 ms |
| Conceitos | 98,18% | 0,8939 | 0,0359 ms |
| Híbrida | 98,18% | 0,8333 | 0,0365 ms |

A busca por conceitos obteve a melhor posição para a primeira fonte nesta amostra. A combinação híbrida mantém sinais lexicais úteis para artigos e termos fora do mapa de sinônimos. Ambas receberam o mesmo impulso de artigo exato na avaliação. Uma consulta de comparação tinha cinco trechos relevantes. O resultado híbrido recuperou quatro entre os cinco primeiros.

O motor sem modelo reproduziu **15/15 estados esperados**, com oito respostas completas, uma parcial e seis abstenções. Duas abstenções refletiram o alcance das sínteses curadas, apesar de a busca encontrar evidência relevante. O rótulo mede o comportamento do motor nesse cenário. A mediana de busca e síntese foi de **0,0551 ms**. As **13 afirmações exibidas** passaram pela conferência literal e foram sustentadas pelos trechos na revisão manual editorial. O teste do validador rejeitou uma citação com texto adulterado e uma referência a trecho fora do contexto. [Resultados por consulta](results/retrieval.json).

## Baseline RAG no Ollama

O motor final usa `qwen2.5:3b` (manifesto Ollama `357c53fb659c`). Das sete consultas, cinco passaram pelo modelo. A pesquisa exata de artigo e a consulta de processo penal fora do recorte foram tratadas pela rota determinística. O fluxo final entregou cinco respostas completas, uma parcial e uma abstenção. O estado esperado ocorreu em **6/7** consultas. A resposta parcial trouxe a comparação e sinalizou falta de fatos de um caso específico, embora a pergunta fosse geral.

O modelo produziu sete afirmações exibidas com referências verificáveis. A revisão manual confirmou a sustentação das sete nas citações. O validador rejeitou outras duas afirmações sem referências válidas. As sínteses curadas substituíram essas duas saídas e contribuíram com uma afirmação cada. A consulta exata contribuiu com mais uma. A abstenção fora do recorte informou a lacuna sem uma conclusão sem fonte.

A mediana de ponta a ponta das cinco consultas que chamaram o Ollama foi de **2,18 s**. A mediana das sete rotas foi de **1,84 s**. A execução inicial com o modelo de código de 14B e uma versão anterior do prompt teve três respostas com JSON inválido em sete consultas. Esse ensaio motivou a troca de modelo e de formato. [Execução final](results/ollama.json) · [Antes da síntese de recuperação](results/ollama-generative.json) · [Ensaio inicial](results/ollama-coder.json).

## LoRA

Qwen2.5-1.5B-Instruct em 4 bits, revisão `8b403126fc14f14cfc99bb4cfa72ecbc129ea677`, com MLX-LM 0.32.2. O ajuste usou 18 exemplos de treino, dois de validação, 36 passos, oito camadas, rank 8 e taxa de aprendizado de 0,0001. A perda de validação passou de 0,927 para 0,451. Os oito testes usaram exatamente os mesmos contextos e prompts em ambos os braços, verificados por SHA-256. A métrica de latência exclui o carregamento de pesos.

| Métrica em oito testes | Qwen base | Qwen + LoRA |
| --- | ---: | ---: |
| JSON válido | 1/8 | 8/8 |
| Afirmações com citação literal verificada | 1 | 0 |
| Afirmações responsivas sustentadas após revisão | 0/1 | 0 emitidas |
| Respondeu com afirmação verificável quando havia evidência | 1/6 | 0/6 |
| Abstenção formal quando faltava evidência | 0/2 | 2/2 |
| Explicou corretamente a lacuna nas abstenções | 0/2 | 0/2 |
| Latência mediana | 1.513,24 ms | 808,28 ms |

A única afirmação do modelo base com uma citação literal era genérica demais para responder à pergunta sobre o marco inicial. O LoRA se absteve nos oito testes e respondeu com lacunas genéricas ou fora do contexto. A mediana menor acompanha respostas mais curtas. O experimento mostrou adesão ao formato e baixa utilidade jurídica, com redução da cobertura nos seis testes com fonte suficiente. O adaptador permanece como artefato experimental. [Treino](results/lora-training.txt) · [Comparação bruta](results/lora-comparison.json) · [Configuração do adaptador](results/adapter/adapter_config.json).

### Separação e dados complementares

A auditoria encontrou zero grupos de origem ou excertos idênticos entre treino, validação e teste, e zero pares de perguntas acima do limiar de Jaccard 0,75 entre splits. A separação é por processo no STJ e por diploma para o Código Penal. As referências cruzadas ao mesmo Tema repetitivo podem compartilhar conceitos. A auditoria mede contaminação pelos exemplos do experimento, sem acesso ao corpus de pré-treino. [Auditoria de splits](results/split-audit.json).

O Legal BR SFT tinha 164.973 linhas, com 13.206 marcadas como penais. Dezessete tinham texto-base e pergunta relacionada ao recorte, todas do Código Penal. A revisão amostral encontrou um exemplo com suporte, um erro no limite de cinco anos e uma extrapolação sobre primariedade. Os 17 ficaram fora do ajuste porque o diploma foi reservado ao teste.

O LegalBench.BR acrescentou duas questões de múltipla escolha alinhadas ao recorte, 202 e 212, com recall@5 de 100% em ambas. O teste complementar mediu recuperação dos artigos de referência. Seis outros itens ficaram reservados ou fora do escore pelo tipo de tarefa, escopo ou ressalvas no gabarito. A questão 724, por exemplo, usa cinco anos exatos onde o inciso exige um período superior. A auditoria achou zero perguntas idênticas ou processos explícitos coincidentes com o treino e zero diplomas em comum nos dois itens pontuados. [Auditoria dos datasets](results/dataset-audit.json).

## Interface e movimento

O Chrome verificou busca, abertura de citações e navegação da demonstração em desktop a 1440 px e em emulação móvel a 390 e 320 px. O roteiro responde a botões e teclas de seta. No celular, o painel retorna o foco ao controle que o abriu. O teste em aparelho físico e a medição de quadros em um celular permanecem pendentes.

| Antes | Depois | Por quê |
| --- | --- | --- |
| A demonstração recarregava o exemplo salvo. | Roteiro em três etapas com troca direcional de até 200 ms. | Mostra a relação entre tese, citação e os dois julgados. |
| Selecionar outra citação mudava o trecho instantaneamente. | Em ações por ponteiro, o trecho entra em 150 ms e a próxima seleção interrompe a transição anterior. | Ajuda a localizar a mudança no painel e mantém o acesso imediato ao texto. |
| O painel móvel animava apenas na entrada. | O painel desliza em 220 ms ao abrir e em 150 ms ao fechar, com mudança de opacidade do fundo. | Mantém a origem espacial do painel e devolve o foco ao controle de abertura. |
| A pesquisa sinalizava espera no botão. | O botão continua sinalizando a espera e o campo exibe uma barra animada por um tempo limitado. | Indica que a consulta começou mesmo quando o Ollama leva alguns segundos. |

A entrada da capa ocorre uma vez. As transições de conteúdo usam `transform` e `opacity`, com movimentos desativados para quem prefere movimento reduzido. Teclas de seta e acionamentos por teclado trocam o passo ou a citação imediatamente. Revisão por código e emulação aprovada. [Skills usadas](https://github.com/emilkowalski/skills/tree/64eb3deb9a5fbfa041faf783e0bc3fd635872e9c).

## Lastro Bench 20K

O benchmark contém 20.000 casos sintéticos reproduzíveis. O [relatório de divisão](results/bench-audit-v4.json) registra 333, 43 e 42 respostas positivas distintas nas três partições. A divisão por dispositivo, documento ou processo evita que a mesma passagem literal atravesse treino, validação e teste. As famílias de perguntas se repetem nas divisões. Os casos são reformulações e variações de contexto com fontes parecidas ou fatos ausentes. A validação verifica a existência literal dos trechos e o vínculo de cada referência. A revisão jurídica individual das 20.000 linhas segue pendente.

A comparação LoRA usou Qwen2.5-1.5B-Instruct quantizado, batch 2, 128 passos e uma amostra fixa de 16 exemplos retidos, dos quais oito exigiam abstenção. Cada modelo recebeu prompts byte a byte idênticos. A rodada usou a divisão de 16.000 itens como origem do *sampling* e executou 256 apresentações de treino. Em validação, a perda foi de 1,231 no início a 0,013 no final, medida sobre quatro batches.

| Métrica | Qwen base | Qwen com LoRA |
|---|---:|---:|
| JSON com campos esperados | 2/16 | 16/16 |
| Fonte esperada entre as citações | 1/8 | 6/8 |
| Reprodução da referência e fonte correta | 0/8 | 6/8 |
| Abstenção declarada em contexto insuficiente | 0/8 | 6/8 |
| Respondeu com citação em contexto insuficiente | 0/8 | 2/8 |
| Latência mediana | 959 ms | 1.150 ms |

O modelo base produziu saídas fora do formato esperado na maioria dos casos. O ajuste melhora o formato e a reprodução das referências nesta amostra. Nos dois erros de insuficiência, o modelo citou um dispositivo em resposta a uma pergunta sobre data de julgamento e atribuiu conteúdo a um artigo cuja fonte foi omitida do contexto. A conferência do ID da citação, sozinha, aceita esse tipo de erro. O adaptador permanece experimental. [Comparação bruta](results/lora-bench-comparison.json) · [Log de treino](results/lora-training-bench.txt)

### Busca, conversa e cobertura externa

Medimos a busca em 29 consultas autorais, 26 com fontes esperadas. O conjunto inclui perguntas usadas para desenvolver e verificar as regras do produto. A latência é da busca local e inclui a chamada ao Ollama nas linhas BGE-M3. Os vetores do acervo são pré-computados. Consultas por dispositivo aplicam o recorte do diploma antes da comparação densa.

| Ranking | Recall@5 | nDCG@5 | Mediana |
|---|---:|---:|---:|
| BM25 | 55,77% | 0,4142 | 0,97 ms |
| Híbrido de texto e conceitos | 59,62% | 0,4748 | 0,95 ms |
| Busca reordenada do Lastro | 100,00% | 0,9009 | 4,47 ms |
| BGE-M3 | 79,49% | 0,6766 | 30,72 ms |
| BGE-M3 + BM25 | 69,23% | 0,5272 | 31,75 ms |
| BGE-M3 + busca reordenada | 96,15% | 0,8897 | 35,41 ms |

A busca reordenada foi adotada como padrão pelas métricas e pelo custo desta rodada. O percentual de 100% se refere às fontes rotuladas deste conjunto pequeno de regressão. A demo de fraude fiscal compara BM25 com a fusão densa, que recuperou as duas penas esperadas nessa consulta. [Resultados e rankings por consulta](results/dense-v4.json)

As 24 consultas de regressão retornaram os estados esperados. As 20 consultas e continuações do teste conversacional também passaram. Em avaliação exploratória com 35 itens do RAG Eval PT-BR, o acervo contém todos os dispositivos esperados em dois itens. O Lastro trouxe síntese nos dois e sinalizou base insuficiente nos 33 restantes após a depuração da rota. O conjunto externo foi usado para depurar e medir cobertura, sem atribuir nota de correção jurídica. [Regressão](results/retrieval-v4.json) · [Conversação](results/conversation-v4.json) · [Cobertura tributária](results/tax-external-v4.json)

### Auditoria de expansão jurisprudencial

O recorte público consultado no STJ-SumBR continha dez registros e um rotulado penal. Nesse registro, a ementa do campo de referência e a seção EMENTA do inteiro teor abordam julgamentos diferentes. A passagem foi excluída da ingestão e o leitor usa a ementa e o voto já conferidos no acervo. A auditoria de amostra não permite estimar a frequência do problema no dataset completo. [Auditoria STJ-SumBR](results/stj-sumbr-audit.json)
