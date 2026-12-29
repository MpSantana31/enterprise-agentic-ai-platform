"""Seleciona 30 casos do dev.jsonl para calibração do juiz (estratificado, determinístico).

Uso: python3 eval/select_calibration.py
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = ROOT / "dataset" / "eval"
DEV = EVAL_DIR / "dev.jsonl"
CAL_DIR = EVAL_DIR / "calibration"
SAMPLE = CAL_DIR / "sample.jsonl"

SEED = 20261228
PER_CATEGORY = {
    "contrato": 8,
    "reembolso": 8,
    "duvida_operacional": 7,
    "fora_de_escopo": 7,
}


def main() -> None:
    rows = [json.loads(line) for line in DEV.read_text(encoding="utf-8").splitlines() if line.strip()]
    by_cat: dict[str, list[dict]] = {}
    for row in rows:
        by_cat.setdefault(row["category"], []).append(row)
    assert set(by_cat) == set(PER_CATEGORY), "categorias divergentes"

    rng = random.Random(SEED)
    chosen: dict[str, list[dict]] = {}
    for cat in sorted(PER_CATEGORY):
        group = sorted(by_cat[cat], key=lambda r: r["id"])
        rng.shuffle(group)
        chosen[cat] = sorted(group[: PER_CATEGORY[cat]], key=lambda r: r["id"])

    # Garante cobertura das 5 classes de erro por troca determinística dentro da mesma categoria
    all_classes = {
        "documento_errado_recuperado",
        "fonte_correta_resposta_errada",
        "alucinacao_sem_fonte",
        "escalonamento_indevido",
        "falha_de_ferramenta",
    }
    in_sample = {r["id"] for group in chosen.values() for r in group}
    present = {r["target_error_class"] for group in chosen.values() for r in group if r["target_error_class"]}
    for missing in sorted(all_classes - present):
        candidates = [
            r for r in sorted(rows, key=lambda r: r["id"])
            if r["target_error_class"] == missing and r["id"] not in in_sample
        ]
        assert candidates, f"nenhum caso dev disponível para a classe {missing}"
        donor = candidates[0]
        cat = donor["category"]
        swap_idx = PER_CATEGORY[cat] - 1
        removed = chosen[cat][swap_idx]
        assert removed["id"] != donor["id"]
        chosen[cat][swap_idx] = donor
        in_sample.remove(removed["id"])
        in_sample.add(donor["id"])

    selected = sorted((r for group in chosen.values() for r in group), key=lambda r: r["id"])
    assert len(selected) == 30
    classes = {r["target_error_class"] for r in selected if r["target_error_class"]}
    assert classes == all_classes, f"amostra não cobre as 5 classes de erro: {sorted(classes)}"

    CAL_DIR.mkdir(parents=True, exist_ok=True)
    SAMPLE.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in selected),
        encoding="utf-8",
    )
    digest = hashlib.sha256(SAMPLE.read_bytes()).hexdigest()
    print(f"amostra: {len(selected)} casos, 5 classes de erro, sha256={digest}")
    print("ids:", ", ".join(r["id"] for r in selected))


if __name__ == "__main__":
    main()
