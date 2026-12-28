"""Atribui o split dev/held_out de forma determinística e registra o checksum do held-out.

Uso: python3 scripts/split_golden.py
Idempotente: a mesma entrada sempre produz o mesmo split e o mesmo MANIFEST.md.
Alterar o held-out após o travamento quebra a validação (scripts/validate_golden.py).
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = ROOT / "dataset" / "eval"
GOLDEN = EVAL_DIR / "golden.jsonl"
DEV = EVAL_DIR / "dev.jsonl"
HELD_OUT = EVAL_DIR / "held_out.jsonl"
MANIFEST = EVAL_DIR / "MANIFEST.md"

SEED = 20261226
DEV_PER_CATEGORY = {
    "contrato": 13,
    "reembolso": 13,
    "duvida_operacional": 12,
    "fora_de_escopo": 12,
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_rows() -> list[dict]:
    return [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )


def main() -> None:
    rows = load_rows()
    if len(rows) != 80:
        raise SystemExit(f"esperado 80 casos, encontrado {len(rows)}")

    by_category: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        by_category[row["category"]].append(row["id"])
    if set(by_category) != set(DEV_PER_CATEGORY):
        raise SystemExit("categorias não conferem com DEV_PER_CATEGORY")

    split_by_id: dict[str, str] = {}
    rng = random.Random(SEED)
    for category, ids in sorted(by_category.items()):
        ids = sorted(ids)
        rng.shuffle(ids)
        for cid in ids[: DEV_PER_CATEGORY[category]]:
            split_by_id[cid] = "dev"
        for cid in ids[DEV_PER_CATEGORY[category] :]:
            split_by_id[cid] = "held_out"

    for row in rows:
        row["split"] = split_by_id[row["id"]]

    write_jsonl(GOLDEN, rows)
    dev_rows = [r for r in rows if r["split"] == "dev"]
    held_rows = [r for r in rows if r["split"] == "held_out"]
    write_jsonl(DEV, dev_rows)
    write_jsonl(HELD_OUT, held_rows)

    held_hash = sha256(HELD_OUT)
    dev_hash = sha256(DEV)
    table = "\n".join(
        f"| {cat} | {len(by_category[cat])} | {DEV_PER_CATEGORY[cat]} | {len(by_category[cat]) - DEV_PER_CATEGORY[cat]} |"
        for cat in sorted(DEV_PER_CATEGORY)
    )

    MANIFEST.write_text(
        f"""# MANIFEST — Golden set D1 (Projeto 3 · Eval)

## Proveniência e etiquetas

- **Domínio (premissa):** Atlas Operations, empresa fictícia de suporte operacional e processamento documental. Regras, valores, prazos e cláusulas são **premissas** sintéticas, com a mesma estrutura exigida pelo vault: documento, pergunta e fonte esperada, sem dado de cliente em repo público.
- **Medido:** contagens, splits e checksums abaixo são valores medidos sobre os arquivos versionados neste repo.
- **Estimado:** alvo de 200 casos para ±5pp fica registrado como próximo passo (fora do escopo do sprint D1–D5).

## Composição (medido)

| Categoria | Total | Dev | Held-out |
|:--|:--:|:--:|:--:|
{table}
| **Total** | **80** | **50** | **30** |

## Split determinístico

- Algoritmo: ordenar IDs por categoria, `random.Random({SEED}).shuffle(ids)`, primeiros N para `dev`, restantes para `held_out`.
- `N` por categoria: `{DEV_PER_CATEGORY}`.
- Arquivo canônico: `golden.jsonl`. `dev.jsonl` e `held_out.jsonl` são derivados e não devem ser editados à mão.
- Durante D2–D4, **somente `dev.jsonl`** é usado para calibração do juiz, ajustes e regressão. `held_out.jsonl` permanece **intocado**.

## Integridade (medido)

| Arquivo | SHA-256 |
|:--|:--|
| `dev.jsonl` | `{dev_hash}` |
| `held_out.jsonl` | `{held_hash}` |

Qualquer alteração em `held_out.jsonl` ou no split faz `pytest` e `make validate-golden` falharem.

## Citações

Toda fonte esperada usa `doc_id#section_id` e é validada contra os arquivos de `dataset/eval/docs/`. `must_cite` é `true` nos 80 casos, inclusive em `fora_de_escopo` (a recusa deve citar `POL-ESCOPO-001#s2`).
""",
        encoding="utf-8",
    )
    print(f"split ok: dev={len(dev_rows)} held_out={len(held_rows)} held_out_sha256={held_hash}")


if __name__ == "__main__":
    main()
