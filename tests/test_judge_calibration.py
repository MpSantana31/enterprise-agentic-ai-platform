"""Testes do juiz — rubric, rótulos, execução e calibração."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))

import calibrate  # noqa: E402

CAL_DIR = ROOT / "dataset" / "eval" / "calibration"
HUMAN = CAL_DIR / "human_labels.jsonl"
JUDGE = CAL_DIR / "judge_labels.jsonl"
SAMPLE = CAL_DIR / "sample.jsonl"
RESPONSES = CAL_DIR / "responses.jsonl"
REPORT = ROOT / "eval" / "calibration_report.md"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_cohen_kappa_casos_conhecidos():
    assert calibrate.cohen_kappa([1, 1, 0, 0], [1, 1, 0, 0]) == pytest.approx(1.0)
    assert calibrate.cohen_kappa([1, 0, 1, 0], [1, 0, 1, 0]) == pytest.approx(1.0)
    assert calibrate.cohen_kappa([1, 1, 0, 0], [0, 0, 1, 1]) == pytest.approx(-1.0)
    # Desacordo sistemático com marginals iguais: κ = -1
    assert calibrate.cohen_kappa(["a", "b"] * 10, ["b", "a"] * 10) == pytest.approx(-1.0)
    # Concordância igual ao acaso: κ = 0
    assert calibrate.cohen_kappa([1, 1, 0, 0], [1, 0, 1, 0]) == pytest.approx(0.0)


def test_weighted_kappa_penaliza_menos_desvios_curtos():
    w = calibrate.linear_weights([1, 2, 3, 4, 5])
    a = [5, 5, 4, 4, 3, 3]
    b_curto = [5, 4, 5, 4, 3, 3]  # mesmas marginais, desvios de 1 ponto
    b_longo = [3, 3, 5, 5, 4, 4]  # mesmas marginais, desvios maiores
    assert calibrate.cohen_kappa(a, b_curto, weights=w) > calibrate.cohen_kappa(a, b_longo, weights=w)


def test_rubric_e_amostra_de_calibracao():
    rubric = (ROOT / "eval" / "rubric.md").read_text(encoding="utf-8")
    for term in ("Faithfulness", "Completude", "Citou fonte", "must_cite", "aprovado", "reprovado"):
        assert term in rubric
    sample = read_jsonl(SAMPLE)
    responses = read_jsonl(RESPONSES)
    assert len(sample) == 30
    assert {r["id"] for r in responses} == {r["id"] for r in sample}
    assert len({r["target_error_class"] for r in sample if r["target_error_class"]}) == 5
    assert all(r["split"] == "dev" for r in sample)


def test_rotulos_humanos_balanceados():
    human = read_jsonl(HUMAN)
    assert len(human) == 30
    assert {r["id"] for r in human} == {r["id"] for r in read_jsonl(SAMPLE)}
    for row in human:
        assert all(1 <= row[d] <= 5 for d in calibrate.DIMENSIONS)
        assert row["verdict"] in {"aprovado", "reprovado"}
        assert row["justification"].strip()
    n_aprovados = sum(r["verdict"] == "aprovado" for r in human)
    assert 10 <= n_aprovados <= 20, f"prevalência desbalanceada: {n_aprovados}/30"


@pytest.mark.skipif(not JUDGE.exists(), reason="juiz ainda não executado")
def test_judge_labels_cegos_e_temperature_zero():
    judge = read_jsonl(JUDGE)
    assert len(judge) == 30
    assert {r["id"] for r in judge} == {r["id"] for r in read_jsonl(SAMPLE)}
    for row in judge:
        assert row["temperature"] == 0
        assert len(row["prompt_sha256"]) == 64
        assert row["verdict"] in {"aprovado", "reprovado"}
        assert all(1 <= row[d] <= 5 for d in calibrate.DIMENSIONS)
        if not any("#s" in s for s in row["cited_sources"]):
            assert row["verdict"] == "reprovado", "regra dura must_cite violada"


@pytest.mark.skipif(not REPORT.exists(), reason="relatório ainda não gerado")
def test_relatorio_de_calibracao():
    text = REPORT.read_text(encoding="utf-8")
    assert "Cohen's κ binário" in text
    assert "JUIZ APROVADO" in text or "INCONCLUSIVO" in text or "JUIZ REPROVADO" in text
    assert "medido" in text and "estimado" in text and "premissa" in text
