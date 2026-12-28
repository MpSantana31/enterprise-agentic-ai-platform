# MANIFEST — Golden set D1 (Projeto 3 · Eval)

## Proveniência e etiquetas

- **Domínio (premissa):** Atlas Operations, empresa fictícia de suporte operacional e processamento documental. Regras, valores, prazos e cláusulas são **premissas** sintéticas, com a mesma estrutura exigida pelo vault: documento, pergunta e fonte esperada, sem dado de cliente em repo público.
- **Medido:** contagens, splits e checksums abaixo são valores medidos sobre os arquivos versionados neste repo.
- **Estimado:** alvo de 200 casos para ±5pp fica registrado como próximo passo (fora do escopo do sprint D1–D5).

## Composição (medido)

| Categoria | Total | Dev | Held-out |
|:--|:--:|:--:|:--:|
| contrato | 20 | 13 | 7 |
| duvida_operacional | 20 | 12 | 8 |
| fora_de_escopo | 20 | 12 | 8 |
| reembolso | 20 | 13 | 7 |
| **Total** | **80** | **50** | **30** |

## Split determinístico

- Algoritmo: ordenar IDs por categoria, `random.Random(20261226).shuffle(ids)`, primeiros N para `dev`, restantes para `held_out`.
- `N` por categoria: `{'contrato': 13, 'reembolso': 13, 'duvida_operacional': 12, 'fora_de_escopo': 12}`.
- Arquivo canônico: `golden.jsonl`. `dev.jsonl` e `held_out.jsonl` são derivados e não devem ser editados à mão.
- Durante D2–D4, **somente `dev.jsonl`** é usado para calibração do juiz, ajustes e regressão. `held_out.jsonl` permanece **intocado**.

## Integridade (medido)

| Arquivo | SHA-256 |
|:--|:--|
| `dev.jsonl` | `1fcfb7409baf06afd5be589c42102da6e1bd6d0949196948c895f663763ee271` |
| `held_out.jsonl` | `b55cd107d654e60d129bf16a6f93abc18f4071b11359e57178b10e73a2f9cfd5` |

Qualquer alteração em `held_out.jsonl` ou no split faz `pytest` e `make validate-golden` falharem.

## Citações

Toda fonte esperada usa `doc_id#section_id` e é validada contra os arquivos de `dataset/eval/docs/`. `must_cite` é `true` nos 80 casos, inclusive em `fora_de_escopo` (a recusa deve citar `POL-ESCOPO-001#s2`).
