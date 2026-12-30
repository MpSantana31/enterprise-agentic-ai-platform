# Enterprise Agentic AI Platform

Plataforma de agentes para solicitações empresariais — contratos, reembolsos, dúvidas operacionais e pedidos fora de escopo — com resposta ancorada em fonte citada, guardrails e aprovação humana.

> Agentes funcionando não bastam. O sistema tem que medir se eles funcionam bem — com dataset versionado, juiz calibrado, intervalo de confiança e gate de regressão.

## O que é medido

| Métrica | O que avalia |
|:--|:--|
| Retrieval Recall@K | Recuperação de documentos relevantes |
| Faithfulness | Fidelidade às fontes |
| Task Success Rate | Sucesso das tarefas |
| Tool Success Rate | Execução das ferramentas |
| Human Escalation Rate | Necessidade de intervenção humana |
| Latency | Tempo de resposta (p50 / p95) |
| Cost per Task | Custo por execução |

O desenho de avaliação usa **fonte citada como falha dura** (`must_cite`), **juiz LLM calibrado por Cohen's κ** e **gate de regressão em CI**. Todos os números do repositório carregam etiqueta `medido`, `estimado` ou `premissa`.

## Arquitetura

```mermaid
flowchart TD
    A["Cliente / Interface"] --> B["FastAPI Gateway"]
    B --> C["Orchestrator"]
    C --> D["Classification Agent"]
    C --> E["Document Retrieval Agent"]
    C --> F["Analysis Agent"]
    D --> G["RAG / PostgreSQL + pgvector"]
    E --> G
    F --> H["Validation & Guardrails"]
    G --> H
    H --> I{"Needs human review?"}
    I -->|Yes| J["Human Approval"]
    I -->|No| K["Final Response"]
    J --> K
    K --> L["Audit & Observability"]
```

**Implementado neste repositório:**

- **API FastAPI** (`app/main.py`) com `/ask` e `/health`.
- **Orquestrador LangGraph** (`app/graph.py`): agente de classificação → agente de recuperação → agente de análise → validação e guardrails → aprovação humana (quando necessário) → resposta final e auditoria.
- **RAG com pgvector** (`app/ingest.py`, `app/retrieval.py`): documentos e seções indexados em PostgreSQL + pgvector local via Docker, embeddings multilíngues gerados com `fastembed` (`paraphrase-multilingual-MiniLM-L12-v2`).
- **Auditoria e observabilidade** (`app/audit.py`): cada execução grava query, categoria, comportamento, fontes citadas, fontes recuperadas, status de aprovação, flags de guardrail e trace dos nós no `audit_log`.
- **Gate de regressão** (`eval/harness.py`, `eval/gate.py`): roda o dev set contra o alvo real, usa o juiz calibrado e falha o build por queda de sucesso (3pp), queda de faithfulness (5pp) ou caso `must_cite` sem fonte.
- **Dataset e juiz calibrado**: golden set de 80 casos e calibração com κ = 0,867 (`gpt-4o-mini`, `temperature = 0`).

**Próximos passos:** relatório estatístico por métrica (IC 95%, latência p50/p95, custo por tarefa), dashboard, demonstração em vídeo e documentação de implantação.

## Orquestração e RAG

| Componente | Implementação |
|:--|:--|
| LLM dos agentes | endpoint compatível com OpenAI (`LLM_MODEL`, padrão `gpt-4o-mini`) |
| Orquestração | `langgraph.graph.StateGraph` com estado tipado, nós de agente e aresta condicional após guardrails |
| Banco vetorial | PostgreSQL 16 + extensão `vector` (`pgvector/pgvector:pg16`), similaridade por cosseno (`<=>`), top-K configurável por `RAG_TOP_K` |
| Embeddings | `fastembed` local (ONNX, CPU), modelo `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384 dimensões) |
| Guardrails | validação de comportamento, citação obrigatória, citações inválidas e citações não recuperadas; encaminha para aprovação humana quando aplicável |
| Aprovação humana | nó dedicado no grafo, com status `pending_human_approval` |
| Auditoria | tabela `audit_log` no Postgres registrada no nó final |
| Observabilidade | trace por nó (latência, fontes, flags) e telemetria de tokens/latência por chamada LLM |

## Golden set

- **80 casos** sintéticos em 4 categorias: contrato, reembolso, dúvida operacional e fora de escopo (20 cada).
- **Split estratificado**: 50 `dev` / 30 `held_out`, com seed fixa e checksum do held-out travado em `dataset/eval/MANIFEST.md`.
- **Taxonomia de 5 classes de erro**: documento errado recuperado, fonte correta com resposta errada, alucinação sem fonte, escalonamento indevido e falha de ferramenta.
- **Todo caso tem `must_cite`**: citação ausente é falha dura, não warning.
- Casos `direto`, `multi_hop` e `adversarial` (premissa falsa, isca de documento, prompt injection, bypass de aprovação).
- **100% autoral**: domínio fictício *Atlas Operations* com 10 documentos sintéticos e seções `doc_id#sN`; nenhum dado de cliente real.

Detalhes em `dataset/eval/DATASET_CARD.md` e `dataset/eval/MANIFEST.md`.

## Juiz LLM e calibração

O juiz avalia cada resposta candidata sem acesso ao gabarito, apenas com a rubric e o corpus documental:

- **Rubric 1–5**: faithfulness, completude e citação (`eval/rubric.md`).
- **`temperature = 0`**, com hash do prompt, tokens e latência registrados por chamada.
- **Regra dura**: resposta sem citação válida `doc_id#sN` é sempre `reprovado`.

Calibração contra 30 casos do `dev.jsonl`, com respostas candidatas balanceadas (juiz `gpt-4o-mini`, `temperature = 0`):

| Métrica | Valor | Etiqueta |
|:--|:--|:--|
| Cohen's κ binário (humano × juiz) | **0,867** | `medido` |
| IC 95% do κ (bootstrap) | [0,667; 1,000] | `estimado` |
| Concordância binária | 28/30 = 93,3% | `medido` |
| Weighted κ linear — faithfulness | 0,849 | `medido` |
| Weighted κ linear — completude | 0,862 | `medido` |
| Weighted κ linear — citação | 0,428 | `medido` |

Relatório completo, matriz de confusão e divergências em `eval/calibration_report.md`. Parâmetros da amostra e do modelo em `eval/calibration_manifest.md`.

## Harness e gate de regressão

O harness roda os **50 casos do `dev.jsonl`** contra o alvo real (LangGraph + pgvector), chama o juiz calibrado e grava `eval/results.jsonl` e `eval/baseline.json`. O `held_out.jsonl` permanece intocado.

O gate (`eval/gate.py`, executado por `make eval` via `pytest -m eval`) falha o build quando:

- `task_success_rate` cai **3pp ou mais** em relação à baseline;
- `faithfulness_rate` (casos com faithfulness ≥ 4) cai **5pp ou mais**;
- qualquer caso `must_cite` sai **sem fonte válida `doc_id#sN`** (falha dura);
- prompts, corpus, rubrica, datasets ou modelos divergem da baseline sem re-baseline explícito.

Baseline congelada no dev set (etiqueta `medido`, `gpt-4o-mini` no alvo e no juiz, `RAG_TOP_K=5`, serial com `--refresh`):

| Métrica | Valor | Etiqueta |
|:--|:--|:--|
| Task Success Rate (juiz `aprovado`) | 70,0% (35/50) | `medido` |
| Faithfulness Rate (nota ≥ 4) | 94,0% (47/50) | `medido` |
| Faithfulness médio | 4,80 / 5 | `medido` |
| Casos `must_cite` sem fonte | 0 | `medido` |
| Retrieval Recall@5 | 0,73 | `medido` |
| Latência p50 / p95 do alvo | 2.897 ms / 4.113 ms | `medido` |
| Tokens médios do alvo por caso | 984,6 | `medido` |

Os testes de regressão incluem uma prova de que respostas sem citação (equivalente a um prompt quebrado) derrubam o build com `GateFailure`, sem depender de rede; o teste também cobre queda simulada de sucesso e de faithfulness e alteração de prompt sem re-baseline.

## Como rodar

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

make db-up             # sobe PostgreSQL + pgvector local via Docker (porta 5433)
make ingest            # baixa/embeda o corpus e ingere no pgvector
make api               # sobe a API FastAPI em :8000

make split-golden      # regenera dev.jsonl, held_out.jsonl e MANIFEST.md (idempotente)
make validate-golden   # valida schema, split, citações e checksum do held-out
make test              # pytest -q
make eval              # roda o gate de regressão (pytest -m eval)
```

Variáveis de ambiente principais:

Copie `.env.example` para `.env` e preencha `OPENAI_API_KEY` (o `.env` está no `.gitignore`).

| Variável | Uso | Padrão |
|:--|:--|:--|
| `DATABASE_URL` | conexão PostgreSQL | `postgresql://agentic:agentic@localhost:5433/agentic` |
| `LLM_BASE_URL` | endpoint OpenAI-compatible dos agentes | `https://api.openai.com/v1` |
| `LLM_MODEL` | modelo dos agentes | `gpt-4o-mini` |
| `LLM_API_KEY` | chave dos agentes (fallback `OPENAI_API_KEY`/`EVAL_LLM_API_KEY`) | — |
| `EVAL_LLM_BASE_URL` | endpoint do juiz (fallback `LLM_BASE_URL`) | `https://api.openai.com/v1` |
| `EVAL_LLM_MODEL` | modelo do juiz | `gpt-4o-mini` |
| `EVAL_LLM_API_KEY` | chave do juiz (fallback `OPENAI_API_KEY`/`LLM_API_KEY`) | — |
| `EMBEDDING_MODEL` | modelo de embedding local | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` |
| `RAG_TOP_K` | trechos recuperados por consulta | `5` |

Para reexecutar a calibração do juiz (endpoint compatível com a API OpenAI):

```bash
.venv/bin/python eval/select_calibration.py
.venv/bin/python eval/judge.py --refresh
.venv/bin/python eval/calibrate.py
```

Para regenerar a baseline após mudança deliberada de prompt/modelo/corpus:

```bash
make baseline          # harness --refresh --freeze-baseline
```

## Estrutura do repositório

```text
app/
  main.py                 # API FastAPI (/ask, /health)
  graph.py                # orquestrador LangGraph (agentes, guardrails, aprovação, auditoria)
  llm.py                  # cliente LLM OpenAI-compatible com cache
  embeddings.py           # embeddings locais (fastembed)
  ingest.py               # ingestão do corpus no pgvector
  retrieval.py            # busca vetorial (cosseno)
  audit.py                # registro no audit_log
  db.py                   # conexão e schema PostgreSQL + pgvector
  corpus.py               # leitura dos documentos sintéticos
  config.py               # configuração por variáveis de ambiente
  prompts/                # prompts versionados dos agentes
docker-compose.yml        # PostgreSQL + pgvector local
dataset/eval/
  golden.jsonl            # 80 casos (arquivo canônico)
  golden.schema.json      # JSON Schema Draft 2020-12
  dev.jsonl               # 50 casos derivados
  held_out.jsonl          # 30 casos derivados (checksum travado)
  docs/                   # corpus sintético (10 documentos, doc_id#sN)
  calibration/            # amostra, respostas candidatas, rótulos e vereditos do juiz
  DATASET_CARD.md
  MANIFEST.md
eval/
  rubric.md               # contrato do juiz (1–5 e regra dura)
  select_calibration.py   # seleção determinística da amostra
  judge.py                # execução do juiz LLM
  calibrate.py            # Cohen's κ, IC e relatório
  harness.py              # roda dev set no alvo real e computa métricas
  gate.py                 # gate de regressão (falha o build)
  baseline.json           # baseline congelada (métricas + hashes de proveniência)
  results.jsonl           # resultado por caso do dev set
  metrics.json            # métricas agregadas do último run
  calibration_manifest.md
  calibration_report.md
scripts/
  split_golden.py         # split determinístico + manifesto
  validate_golden.py      # validação de schema e regras
tests/                    # pytest
```

## Limitações e próximos passos

- **Corpus controlado**: adequado para validar o harness de avaliação, não para estimar generalização a documentos reais; validação externa com dados públicos licenciados e anonimizados fica como próximo passo.
- **Tamanho amostral**: com 80 casos e 85% de acerto, o IC 95% fica em ~77–93%; o alvo de 200 casos (±5pp) fica registrado como próximo passo.
- **Calibração**: os rótulos de referência usados no κ são rascunho autoral e devem passar por conferência humana antes de virarem evidência definitiva.
- **Held-out intocado**: qualquer alteração em `held_out.jsonl` quebra `make validate-golden` e `make test`.
