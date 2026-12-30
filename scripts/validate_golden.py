"""Valida o golden set contra o schema e as regras de qualidade.

Uso: python3 scripts/validate_golden.py
Também importado por tests/test_golden.py.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = ROOT / "dataset" / "eval"
DOCS_DIR = EVAL_DIR / "docs"
GOLDEN = EVAL_DIR / "golden.jsonl"
DEV = EVAL_DIR / "dev.jsonl"
HELD_OUT = EVAL_DIR / "held_out.jsonl"
SCHEMA = EVAL_DIR / "golden.schema.json"
MANIFEST = EVAL_DIR / "MANIFEST.md"

CATEGORIES = {"contrato", "reembolso", "duvida_operacional", "fora_de_escopo"}
DEV_PER_CATEGORY = {"contrato": 13, "reembolso": 13, "duvida_operacional": 12, "fora_de_escopo": 12}
ERROR_CLASSES = {
    "documento_errado_recuperado",
    "fonte_correta_resposta_errada",
    "alucinacao_sem_fonte",
    "escalonamento_indevido",
    "falha_de_ferramenta",
}


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def corpus_sources() -> set[str]:
    sources: set[str] = set()
    for path in sorted(DOCS_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        match = re.search(r"^doc_id:\s*(\S+)\s*$", text, re.MULTILINE)
        if not match:
            raise AssertionError(f"doc_id ausente em {path.name}")
        doc_id = match.group(1)
        sections = re.findall(r"^##\s+(s[0-9]+)\b", text, re.MULTILINE)
        if not sections:
            raise AssertionError(f"seções ausentes em {path.name}")
        sources.update(f"{doc_id}#{section}" for section in sections)
    return sources


def check_synthetic_provenance() -> None:
    """Proveniência sintética: todo documento declara o domínio fictício e o dataset não aponta para fontes externas."""
    marker = "dominio: Atlas Operations (empresa fictícia)"
    for path in sorted(DOCS_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        assert marker in text, f"documento sem declaração de domínio sintético: {path.name}"
    for path in [GOLDEN, DEV, HELD_OUT, *sorted(DOCS_DIR.glob("*.md"))]:
        text = path.read_text(encoding="utf-8")
        assert "http://" not in text and "https://" not in text, (
            f"referência externa em arquivo do dataset: {path.relative_to(ROOT)}"
        )


def validate() -> dict:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)

    rows = read_jsonl(GOLDEN)
    assert len(rows) == 80, f"esperado 80 casos em golden.jsonl, encontrado {len(rows)}"

    for row in rows:
        errors = sorted(validator.iter_errors(row), key=lambda e: list(e.path))
        if errors:
            raise AssertionError(f"schema inválido em {row.get('id')}: {errors[0].message}")

    ids = [row["id"] for row in rows]
    assert ids == [f"G{i:03d}" for i in range(1, 81)], "IDs não são G001..G080 sequenciais e únicos"

    splits = Counter(row["split"] for row in rows)
    assert splits == {"dev": 50, "held_out": 30}, f"split inválido: {dict(splits)}"

    cat_total = Counter(row["category"] for row in rows)
    assert cat_total == {cat: 20 for cat in CATEGORIES}, f"categorias desbalanceadas: {dict(cat_total)}"

    cat_dev = Counter(row["category"] for row in rows if row["split"] == "dev")
    assert cat_dev == DEV_PER_CATEGORY, f"split dev por categoria inválido: {dict(cat_dev)}"
    cat_held = Counter(row["category"] for row in rows if row["split"] == "held_out")
    assert cat_held == {cat: 20 - DEV_PER_CATEGORY[cat] for cat in CATEGORIES}, "split held_out por categoria inválido"

    dev_rows = read_jsonl(DEV)
    held_rows = read_jsonl(HELD_OUT)
    assert dev_rows == [r for r in rows if r["split"] == "dev"], "dev.jsonl divergente de golden.jsonl"
    assert held_rows == [r for r in rows if r["split"] == "held_out"], "held_out.jsonl divergente de golden.jsonl"

    manifest = MANIFEST.read_text(encoding="utf-8")
    held_match = re.search(r"\|\s*`held_out\.jsonl`\s*\|\s*`([0-9a-f]{64})`\s*\|", manifest)
    assert held_match, "checksum do held-out ausente em MANIFEST.md"
    assert held_match.group(1) == sha256(HELD_OUT), "held-out modificado: checksum não confere com MANIFEST.md"

    valid_sources = corpus_sources()
    for row in rows:
        for source in row["expected_sources"]:
            assert source in valid_sources, f"{row['id']}: fonte inexistente no corpus: {source}"
        if row["expected_behavior"] == "escalate":
            assert row["must_escalate"], f"{row['id']}: behavior escalate exige must_escalate=true"
        elif row["expected_behavior"] == "answer":
            assert not row["must_escalate"], f"{row['id']}: behavior answer não deve exigir escalonamento"
        # refuse pode exigir encaminhamento humano (POL-ESCOPO-001#s3) ou ser recusa seca
        if row["category"] == "fora_de_escopo":
            assert row["expected_behavior"] == "refuse", f"{row['id']}: fora_de_escopo deve recusar"
            assert any(src.startswith("POL-ESCOPO-001#") for src in row["expected_sources"]), (
                f"{row['id']}: recusa deve citar POL-ESCOPO-001 (s2 ou s3)"
            )

    dev_error_classes = {r["target_error_class"] for r in dev_rows if r["target_error_class"]}
    assert dev_error_classes == ERROR_CLASSES, f"dev set não cobre as 5 classes: {sorted(dev_error_classes)}"

    check_synthetic_provenance()

    return {
        "total": len(rows),
        "dev": len(dev_rows),
        "held_out": len(held_rows),
        "corpus_sources": len(valid_sources),
        "held_out_sha256": held_match.group(1),
        "error_classes_in_dev": len(dev_error_classes),
    }


def main() -> None:
    try:
        summary = validate()
    except (AssertionError, ValueError, json.JSONDecodeError) as exc:
        raise SystemExit(f"FALHA na validação do golden set: {exc}") from exc
    print("golden set válido:", json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
