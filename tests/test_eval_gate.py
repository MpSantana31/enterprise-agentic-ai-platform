"""Testes do gate de regressão (pytest -m eval) sobre o alvo LangGraph + pgvector."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval import gate, harness  # noqa: E402

pytestmark = [
    pytest.mark.eval,
    pytest.mark.skipif(
        not harness.RESULTS.exists() or not harness.BASELINE.exists(),
        reason="baseline do harness ainda não gerada",
    ),
]


def load_state():
    results = harness.read_jsonl(harness.RESULTS)
    baseline = json.loads(harness.BASELINE.read_text(encoding="utf-8"))
    return results, baseline


def test_gate_passa_com_resultados_atuais():
    metrics = gate.run_gate()
    assert metrics["n"] == 50
    assert metrics["must_cite_violations"] == 0


def test_gate_falha_quando_caso_must_cite_fica_sem_fonte():
    results, baseline = load_state()
    mutated = copy.deepcopy(results)
    victim = next(r for r in mutated if r["cited_sources"])
    victim["cited_sources"] = []
    with pytest.raises(gate.GateFailure) as exc_info:
        gate.check_results(mutated, baseline)
    assert any("must_cite" in v for v in exc_info.value.violations)


def test_gate_falha_quando_task_success_cai_3pp():
    results, baseline = load_state()
    mutated = copy.deepcopy(results)
    approved = [r for r in mutated if r["judge"]["verdict"] == "aprovado"]
    assert len(approved) >= 2, "baseline precisa de aprovados para o teste de queda"
    for row in approved[:2]:  # 2/50 = 4pp
        row["judge"]["verdict"] = "reprovado"
    with pytest.raises(gate.GateFailure) as exc_info:
        gate.check_results(mutated, baseline)
    assert any("task_success_rate" in v for v in exc_info.value.violations)


def test_gate_falha_quando_faithfulness_cai_5pp():
    results, baseline = load_state()
    mutated = copy.deepcopy(results)
    faithful = [r for r in mutated if r["judge"]["faithfulness"] >= 4]
    assert len(faithful) >= 3, "baseline precisa de casos com faithfulness >= 4"
    for row in faithful[:3]:  # 3/50 = 6pp
        row["judge"]["faithfulness"] = 1
    with pytest.raises(gate.GateFailure) as exc_info:
        gate.check_results(mutated, baseline)
    assert any("faithfulness_rate" in v for v in exc_info.value.violations)


def test_prompt_quebrado_derruba_o_build():
    """Simula saída sem a regra de citação (prompt quebrado): 0 fontes e resposta reprovada."""
    results, baseline = load_state()
    mutated = copy.deepcopy(results)
    for row in mutated:
        row["cited_sources"] = []
        row["must_cite_violation"] = True
        row["judge"].update({"verdict": "reprovado", "faithfulness": 1, "completeness": 1, "citation": 1})
    with pytest.raises(gate.GateFailure) as exc_info:
        gate.check_results(mutated, baseline)
    joined = " | ".join(exc_info.value.violations)
    assert "must_cite" in joined
    assert "task_success_rate" in joined
    assert "faithfulness_rate" in joined


def test_gate_falha_quando_prompt_muda_sem_rebaseline():
    results, baseline = load_state()
    tampered = copy.deepcopy(baseline)
    tampered["analysis_prompt_sha256"] = "0" * 64
    with pytest.raises(gate.GateFailure) as exc_info:
        gate.check_results(results, tampered)
    assert any("analysis_prompt_sha256" in v for v in exc_info.value.violations)
