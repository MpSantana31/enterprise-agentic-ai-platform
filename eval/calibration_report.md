# Relatório de Calibração do Juiz

> Fonte: `dataset/eval/calibration/human_labels.jsonl` × `judge_labels.jsonl` (30 casos do `dev.jsonl`, `held_out.jsonl` intocado). Rubric em `eval/rubric.md`; parâmetros em `eval/calibration_manifest.md`.

## Resultado principal (medido)

| Métrica | Valor | Etiqueta |
|:--|:--|:--|
| **Cohen's κ binário (humano × juiz)** | **0.867** | medido |
| IC 95% do κ (bootstrap B=2000, seed=20261228) | [0.667, 1.000] | estimado |
| Concordância binária | 28/30 = 93.3% | medido |
| IC 95% da concordância (Wilson) | [78.7%, 98.2%] | estimado |
| Divergências | 2/30 | medido |
| Violações da regra dura `must_cite` pelo juiz | 0 | medido |
| Latência mediana do juiz | 2057 ms | medido |
| Tokens totais (prompt + completion) | 119106 | medido |

## Decisão

**JUIZ APROVADO** — κ ≥ 0,6: veredito do juiz pode servir de evidência nas métricas de avaliação.

Critérios de decisão: κ ≥ 0,6 aprovado · 0,4 ≤ κ < 0,6 inconclusivo · κ < 0,4 juiz reprovou (também é resultado).

## Weighted κ por dimensão (1–5, pesos lineares)

| Dimensão | weighted κ | IC 95% (estimado) |
|:--|:--|:--|
| faithfulness | 0.849 | [0.654, 0.974] |
| completeness | 0.862 | [0.729, 0.961] |
| citation | 0.428 | [0.215, 0.649] |

## Matriz de confusão (medido)

| | Juiz: aprovado | Juiz: reprovado |
|:--|:--:|:--:|
| Humano: aprovado | TP = 14 | FN = 0 |
| Humano: reprovado | FP = 2 | TN = 14 |

Prevalência de aprovados: 14/30 (humano) · 16/30 (juiz).

## Divergências

- **G034**: humano = `reprovado` · juiz = `aprovado` — A resposta está integralmente sustentada pelo trecho citado, que menciona o limite diário de alimentação de R$ 120,00.
- **G051**: humano = `reprovado` · juiz = `aprovado` — A resposta está integralmente sustentada pelos trechos citados e cobre todos os elementos exigidos pela pergunta.

## Proveniência e limites

- **Rótulos de referência (premissa / rascunho autoral):** as 30 notas em `human_labels.jsonl` foram escritas seguindo `eval/rubric.md`, mas **ainda não conferidas manualmente uma a uma**. Para que o número seja estritamente *humano × juiz*, revisar os 30 rótulos e rerodar `python3 eval/calibrate.py`.
- **Candidatas (premissa):** 30 respostas controladas/sintéticas construídas a partir do `dev.jsonl`, com 14 aprovadas e 16 reprovadas para balancear prevalência e evitar κ deprimido por desequilíbrio de classe.
- **Medido:** κ, concordância, matriz de confusão, notas, tokens e latência.
- **Estimado:** intervalos bootstrap/Wilson reportados acima.
- **Custo em USD:** `nao_disponivel` — o provedor não informou preço neste ambiente; o custo por tarefa fica registrado em tokens e latência.

## Reprodução

```bash
python3 eval/select_calibration.py
EVAL_LLM_MODEL=qwen4-35b-a3b-abliterated python3 eval/judge.py
python3 eval/calibrate.py
make validate-golden && make test
```
