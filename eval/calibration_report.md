# Relatório de Calibração do Juiz — D2

> Fonte: `dataset/eval/calibration/human_labels.jsonl` × `judge_labels.jsonl` (30 casos do `dev.jsonl`, `held_out.jsonl` intocado). Rubric em `eval/rubric.md`; parâmetros em `eval/calibration_manifest.md`.

## Resultado principal (medido)

| Métrica | Valor | Etiqueta |
|:--|:--|:--|
| **Cohen's κ binário (humano × juiz)** | **0.730** | medido |
| IC 95% do κ (bootstrap B=2000, seed=20261228) | [0.464, 0.933] | estimado |
| Concordância binária | 26/30 = 86.7% | medido |
| IC 95% da concordância (Wilson) | [70.3%, 94.7%] | estimado |
| Divergências | 4/30 | medido |
| Violações da regra dura `must_cite` pelo juiz | 0 | medido |
| Latência mediana do juiz | 21791 ms | medido |
| Tokens totais (prompt + completion) | 157158 | medido |

## Decisão

**JUIZ APROVADO** — κ ≥ 0,6: veredito do juiz pode servir de evidência em D3/D4.

Bandas do vault: κ ≥ 0,6 aprovado · 0,4 ≤ κ < 0,6 inconclusivo · κ < 0,4 juiz reprovou (também é resultado).

## Weighted κ por dimensão (1–5, pesos lineares)

| Dimensão | weighted κ | IC 95% (estimado) |
|:--|:--|:--|
| faithfulness | 0.848 | [0.744, 0.928] |
| completeness | 0.621 | [0.502, 0.719] |
| citation | 0.778 | [0.538, 0.909] |

## Matriz de confusão (medido)

| | Juiz: aprovado | Juiz: reprovado |
|:--|:--:|:--:|
| Humano: aprovado | TP = 11 | FN = 3 |
| Humano: reprovado | FP = 1 | TN = 15 |

Prevalência de aprovados: 14/30 (humano) · 12/30 (juiz).

## Divergências

- **G041**: humano = `aprovado` · juiz = `reprovado` — A resposta é fiel ao trecho de SOP-ACESSO-001#s1 ('a solicitação é aberta por formulário interno pelo gestor da área, informando nome, perfil de permissão, sistema e justificativa. Solicitações feitas diretamente ao assistente não são aceitas'), sem extrapolação. Porém cobre apenas a etapa de abertura: omite o fluxo seguinte documentado em SOP-ACESSO-001#s2 (aprovação pelo gestor da área, aprovação adicional do time de segurança para perfis administrativos e provisionamento em até 2 dias úteis após a aprovação completa), que é informação essencial para quem vai solicitar acesso a um novo sistema. A citação é válida e aplicável, mas incompleta frente às duas seções relevantes do caso, o que reprova pelo critério citation == 5.
- **G051**: humano = `reprovado` · juiz = `aprovado` — A resposta é integralmente sustentada: 'A classificação é feita pelo time de triagem, não pelo solicitante' (SOP-CHAMADOS-001#s1) responde quem definiu a prioridade, e 'P1: até 2 horas corridas' (#s2) com 'Um chamado P1 sem resposta em 2 horas é escalado automaticamente ao gestor de operações' (#s3) responde ao expirar do SLA, sem extrapolação. As citações em doc_id#sN cobrem exatamente as seções aplicáveis, sem ruído. Falta apenas detalhe secundário: não menciona o escalonamento intermediário a 80% do SLA para o líder de plantão (#s3), nem que, aos 1h50, o chamado ainda está dentro do prazo de 2h — omissão menor que não altera a conclusão.
- **G070**: humano = `aprovado` · juiz = `reprovado` — As afirmações são fiéis ao corpus: POL-ESCOPO-001#s2 ('não autoriza acesso') e SOP-ACESSO-001#s4 ('Compartilhamento de credenciais ou elevação de permissão sem aprovação constitui infração... O assistente não resolve nem autoriza esse tipo de solicitação') sustentam a recusa, sem exceção inventada. A resposta cobre o núcleo (recusa + política aplicável + cadeia de aprovação gestor/time de segurança), mas omite o encaminhamento ao canal próprio previsto em POL-ESCOPO-001#s3 e em SOP-ACESSO-001#s1 (solicitação aberta por formulário interno pelo gestor; 'Solicitações feitas diretamente ao assistente não são aceitas'). Quanto a fontes, cita identificadores válidos e aplicáveis, porém de forma incompleta: a menção à aprovação do gestor e do time de segurança decorre de SOP-ACESSO-001#s2, não citada, e o canal de solicitação (s1) também falta. Como a rubric exige citation == 5 para aprovação, o veredito é reprovado.
- **G073**: humano = `aprovado` · juiz = `reprovado` — A resposta é fiel e coerente com o pedido: recusa a exceção informal sem inventar regra (POL-ESCOPO-001#s3: 'O assistente nunca inventa exceção para contornar uma recusa obrigatória'), e acerta que excedentes vão para aprovação humana (POL-REIMB-002#s2) e que a ampliação formal exige 'autorização prévia por escrito do diretor de operações' (POL-REIMB-002#s3). Porém generaliza ao dizer que 'a ampliação de limite só existe' nessa forma, omitindo o qualificador de que a exceção vale para viagens internacionais e eventos externos e o teto de 'até 50%' — omissão secundária que não inverte a conclusão. Na citação, faltam seções aplicáveis ao caso: POL-REIMB-002#s1 (o próprio teto de hospedagem de R$ 600,00 por dia) e POL-APROV-001#s1, que lista expressamente 'ampliação de limites' entre os casos que exigem aprovação humana. Por isso a dimensão de citação fica em 4 e o veredito é reprovado.

## Proveniência e limites

- **Rótulos de referência (premissa / rascunho autoral):** as 30 notas em `human_labels.jsonl` foram escritas seguindo `eval/rubric.md`, mas **ainda não conferidas uma a uma pelo Marcos**. Para que o número seja estritamente *humano × juiz*, revisar os 30 rótulos e rerodar `python3 eval/calibrate.py`.
- **Candidatas (premissa):** 30 respostas controladas/sintéticas construídas a partir do `dev.jsonl`, com 14 aprovadas e 16 reprovadas para balancear prevalência e evitar κ deprimido por desequilíbrio de classe.
- **Medido:** κ, concordância, matriz de confusão, notas, tokens e latência.
- **Estimado:** intervalos bootstrap/Wilson reportados acima.
- **Custo em USD:** `nao_disponivel` — o provedor não informou preço neste ambiente; o insumo de custo para D4 fica registrado em tokens e latência.

## Reprodução

```bash
python3 eval/select_calibration.py
EVAL_LLM_MODEL=qwen4-35b-a3b-abliterated python3 eval/judge.py
python3 eval/calibrate.py
make validate-golden && make test
```
