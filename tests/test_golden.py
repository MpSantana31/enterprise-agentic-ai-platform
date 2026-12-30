"""Testes do golden set — Enterprise Agentic AI Platform.

Execução: pytest -q (ou make validate-golden).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validate_golden as vg  # noqa: E402


@pytest.fixture(scope="module")
def summary():
    return vg.validate()


def test_golden_set_valido_por_schema_e_regras(summary):
    assert summary["total"] == 80
    assert summary["dev"] == 50
    assert summary["held_out"] == 30
    assert summary["error_classes_in_dev"] == 5


def test_todo_caso_tem_must_cite_e_fontes_existentes():
    rows = vg.read_jsonl(vg.GOLDEN)
    sources = vg.corpus_sources()
    assert all(row["must_cite"] is True for row in rows)
    for row in rows:
        assert row["expected_sources"], row["id"]
        assert all(src in sources for src in row["expected_sources"]), row["id"]


def test_held_out_intocado(summary):
    assert vg.sha256(vg.HELD_OUT) == summary["held_out_sha256"]


def test_split_e_idempotente():
    import split_golden

    before = {vg.DEV.read_bytes(), vg.HELD_OUT.read_bytes(), vg.GOLDEN.read_bytes()}
    split_golden.main()
    after = {vg.DEV.read_bytes(), vg.HELD_OUT.read_bytes(), vg.GOLDEN.read_bytes()}
    assert before == after
