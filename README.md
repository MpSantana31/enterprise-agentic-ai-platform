# Enterprise Agentic AI Platform — Sprint de Eval

Dataset de avaliação e harness de medição do Projeto 3. **D1 (Golden set) implementado.**

## Reprodutibilidade

```bash
python3 -m pip install -e ".[dev]"
make split-golden      # idempotente: regenera dev.jsonl, held_out.jsonl e MANIFEST.md
make validate-golden   # valida schema, split, citações e checksum do held-out
make test              # pytest -q
```

## Estado do sprint

| Dia | Entregável | Estado |
|:--|:--|:--|
| D1 | Golden set: 80 casos, 4 categorias, split 50/30, taxonomia de 5 classes de erro | ✅ |
| D2 | Juiz LLM calibrado por Cohen's κ ≥ 0,6 | a fazer |
| D3 | Harness de regressão em `pytest -m eval` com gate em CI | a fazer |
| D4 | IC 95%, custo por tarefa, latência p50/p95 | a fazer |
| D5 | README final, gráficos e post | a fazer |

## Regras do dataset

- **100% sintético** (domínio fictício *Atlas Operations*): nenhum dado de cliente real.
- **Todo caso com `must_cite: true`**: citação ausente é falha dura, não warning.
- **Held-out intocado** durante D2–D4: checksum travado em `dataset/eval/MANIFEST.md`.
- Nenhum número sem etiqueta `medido`, `estimado` ou `premissa`.

Ver `dataset/eval/DATASET_CARD.md` e `dataset/eval/MANIFEST.md`.
