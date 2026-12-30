"""Gate de regressão: falha o build quando a qualidade ou a citação regride.

Regras:
- task_success_rate cai 3pp ou mais em relação à baseline;
- faithfulness_rate cai 5pp ou mais;
- qualquer caso must_cite sem fonte válida doc_id#sN;
- baseline/proveniência divergente (prompts, dataset, corpus, rubrica ou modelos sem re-baseline).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from eval import harness  # noqa: E402

TASK_SUCCESS_MAX_DROP = 0.03
FAITHFULNESS_MAX_DROP = 0.05
EPS = 1e-9


class GateFailure(AssertionError):
    def __init__(self, message: str, violations: list[str] | None = None):
        super().__init__(message)
        self.violations = violations or [message]


def check_results(
    results: list[dict],
    baseline: dict,
    *,
    classify_prompt: Path = config.CLASSIFY_PROMPT,
    analysis_prompt: Path = config.ANALYSIS_PROMPT,
    dev_path: Path = harness.DEV,
    held_out_path: Path = harness.HELD_OUT,
    rubric_path: Path = harness.RUBRIC,
) -> dict:
    metrics = harness.compute_metrics(results)
    base = baseline["metrics"]
    violations: list[str] = []

    if metrics["must_cite_violations"] > 0:
        bad_ids = [r["id"] for r in results if r.get("must_cite", True) and not r.get("cited_sources")]
        violations.append(
            f"must_cite: {metrics['must_cite_violations']} caso(s) sem fonte válida ({', '.join(bad_ids[:10])})"
        )

    drop_success = base["task_success_rate"] - metrics["task_success_rate"]
    if drop_success + EPS >= TASK_SUCCESS_MAX_DROP:
        violations.append(
            "task_success_rate caiu "
            f"{drop_success * 100:.1f}pp (baseline {base['task_success_rate']:.3f} -> atual {metrics['task_success_rate']:.3f}; limite {TASK_SUCCESS_MAX_DROP * 100:.0f}pp)"
        )

    drop_faith = base["faithfulness_rate"] - metrics["faithfulness_rate"]
    if drop_faith + EPS >= FAITHFULNESS_MAX_DROP:
        violations.append(
            "faithfulness_rate caiu "
            f"{drop_faith * 100:.1f}pp (baseline {base['faithfulness_rate']:.3f} -> atual {metrics['faithfulness_rate']:.3f}; limite {FAITHFULNESS_MAX_DROP * 100:.0f}pp)"
        )

    current_hashes = {
        "classify_prompt_sha256": harness.sha256_file(classify_prompt),
        "analysis_prompt_sha256": harness.sha256_file(analysis_prompt),
        "rubric_sha256": harness.sha256_file(rubric_path),
        "corpus_sha256": harness.corpus_sha256(),
        "dev_sha256": harness.sha256_file(dev_path),
        "held_out_sha256": harness.sha256_file(held_out_path),
    }
    for name, current in current_hashes.items():
        if baseline.get(name) != current:
            violations.append(f"proveniência divergente da baseline: {name} (re-baseline explícito necessário)")

    if config.llm_model() != baseline.get("target_model"):
        violations.append(
            f"modelo do alvo divergente da baseline: {config.llm_model()} != {baseline.get('target_model')}"
        )
    if config.judge_model() != baseline.get("judge_model"):
        violations.append(
            f"modelo do juiz divergente da baseline: {config.judge_model()} != {baseline.get('judge_model')}"
        )
    if config.llm_base_url() != baseline.get("target_base_url"):
        violations.append(
            f"endpoint do alvo divergente da baseline: {config.llm_base_url()} != {baseline.get('target_base_url')}"
        )
    if config.judge_base_url() != baseline.get("judge_base_url"):
        violations.append(
            f"endpoint do juiz divergente da baseline: {config.judge_base_url()} != {baseline.get('judge_base_url')}"
        )
    if config.embedding_model() != baseline.get("embedding_model"):
        violations.append(
            f"modelo de embedding divergente da baseline: {config.embedding_model()} != {baseline.get('embedding_model')}"
        )
    if config.rag_top_k() != baseline.get("retrieval_k"):
        violations.append(
            f"retrieval_k divergente da baseline: {config.rag_top_k()} != {baseline.get('retrieval_k')}"
        )

    result_k = {r.get("retrieval_k") for r in results if r.get("retrieval_k") is not None}
    if result_k and result_k != {baseline.get("retrieval_k")}:
        violations.append(f"retrieval_k dos resultados divergente da baseline: {sorted(result_k)}")

    if violations:
        raise GateFailure("gate de regressão falhou: " + " | ".join(violations), violations)
    return metrics


def run_gate(
    results_path: Path = harness.RESULTS,
    baseline_path: Path = harness.BASELINE,
) -> dict:
    results = harness.read_jsonl(results_path)
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    return check_results(results, baseline)


if __name__ == "__main__":
    try:
        metrics = run_gate()
    except GateFailure as exc:
        raise SystemExit(str(exc)) from exc
    print("gate ok:", json.dumps(metrics, ensure_ascii=False))
