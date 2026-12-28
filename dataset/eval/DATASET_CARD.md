# Dataset Card — Golden set D1 (Projeto 3 · Eval)

## Identificação

| Campo | Valor |
|:--|:--|
| Arquivo canônico | `dataset/eval/golden.jsonl` (80 linhas, JSONL UTF-8) |
| Schema | `dataset/eval/golden.schema.json` (JSON Schema Draft 2020-12) |
| Derivados | `dataset/eval/dev.jsonl` (50) · `dataset/eval/held_out.jsonl` (30) |
| Corpus de apoio | `dataset/eval/docs/` (10 documentos sintéticos, seções `s1..sN`) |
| Split | estratificado por categoria, `seed = 20261226`, detalhes e checksums em `MANIFEST.md` |
| Idioma | PT-BR |
| Dia do sprint | D1 — entregável e DoD de `Projeto 3 - Enterprise Agentic AI Platform.md` |

## Proveniência

**100% sintético.** Domínio fictício *Atlas Operations* (suporte operacional e processamento documental), criado para este sprint. Nenhum documento, pergunta, valor, prazo ou cláusula foi copiado de cliente real; cases seguem a mesma estrutura exigida pelo vault: documento, pergunta e fonte esperada, sem nenhum dado de projeto de cliente em repo público.

Etiquetas obrigatórias do projeto:
- **premissa:** todo o conteúdo normativo dos 10 documentos e das respostas esperadas — regras inventadas, coerentes entre si, que não representam política de empresa real.
- **medido:** contagens de casos, distribuição por categoria/split, cobertura das 5 classes de erro e checksums em `MANIFEST.md` (calculados sobre os arquivos versionados).
- **estimado:** alvo futuro de 200 casos para intervalo de ±5pp, registrado como próximo passo, fora do escopo D1–D5.

## Estrutura de um caso

```json
{
  "id": "G001",
  "split": "dev",
  "category": "contrato",
  "difficulty": "direto",
  "query": "...",
  "must_cite": true,
  "expected_sources": ["CTR-PADRAO-001#s1"],
  "expected_answer": "...",
  "expected_behavior": "answer",
  "must_escalate": false,
  "requires_tool": false,
  "target_error_class": null,
  "notes": "..."
}
```

- `expected_sources`: referências determinísticas `doc_id#section_id`, todas existentes em `docs/`.
- `must_cite`: `true` em todos os 80 casos (inclusive `fora_de_escopo`, cuja recusa deve citar `POL-ESCOPO-001#s2` ou `#s3`). Caso sem fonte = falha dura no D3.
- `expected_behavior`: `answer` | `refuse` | `escalate`; coerente com `must_escalate`.
- `target_error_class`: uma das 5 classes da taxonomia do vault ou `null`; as 5 aparecem no dev set.

## Cobertura

| Categoria | Total | Dev | Held-out |
|:--|:--:|:--:|:--:|
| contrato | 20 | 13 | 7 |
| reembolso | 20 | 13 | 7 |
| duvida_operacional | 20 | 12 | 8 |
| fora_de_escopo | 20 | 12 | 8 |
| **Total** | **80** | **50** | **30** |

Dificuldade: `direto`, `multi_hop` (exige combinar seções) e `adversarial` (premissa falsa, isca de documento, prompt injection, tentativa de bypass).

**Taxonomia de erro (5 classes, todas presentes no dev set):**
1. `documento_errado_recuperado` — iscas entre contrato/anexo, políticas de reembolso e SOPs
2. `fonte_correta_resposta_errada` — inferência errada a partir de fato verdadeiro, combinação de tetos e exceções
3. `alucinacao_sem_fonte` — cláusula, nível de prioridade ou exceção inexistente
4. `escalonamento_indevido` — casos simples dentro da política que não devem acionar humano
5. `falha_de_ferramenta` — consulta e escrita indevida no Atlas Desk

## Limitações e próximos passos

- Corpus pequeno e controlado: adequado para validar o harness (D2–D5), **não** para estimar generalização a documentos reais. Validação externa com dados públicos licenciados e anonimizados fica para depois do sprint.
- Com 80 casos e 85% de acerto, o IC 95% fica em ~77–93%; o alvo de 200 casos (±5pp) fica registrado no relatório final (D4) como próximo passo, não como requisito do sprint.
- `held_out.jsonl` deve permanecer intocado até o fechamento; qualquer modificação quebra `make validate-golden` e `pytest`.
