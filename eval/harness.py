"""Harness de regressão: roda o dev set contra o alvo real (LangGraph + pgvector) e o juiz.

Uso:
    python3 eval/harness.py              # usa cache quando disponível
    python3 eval/harness.py --refresh    # reexecuta chamadas LLM (serial, latência limpa)
    python3 eval/harness.py --refresh --freeze-baseline
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from app.graph import answer_query  # noqa: E402
from app.llm import chat as llm_chat  # noqa: E402
from eval import judge  # noqa: E402

DEV = ROOT / "dataset" / "eval" / "dev.jsonl"
HELD_OUT = ROOT / "dataset" / "eval" / "held_out.jsonl"
RUBRIC = ROOT / "eval" / "rubric.md"
RESULTS = ROOT / "eval" / "results.jsonl"
METRICS = ROOT / "eval" / "metrics.json"
BASELINE = ROOT / "eval" / "baseline.json"

MAX_JUDGE_TOKENS = 2500


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def corpus_sha256() -> str:
    digest = hashlib.sha256()
    for path in sorted((ROOT / "dataset" / "eval" / "docs").glob("*.md")):
        digest.update(path.name.encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def response_for_judge(target_output: dict) -> str:
    sources = ", ".join(target_output["cited_sources"]) if target_output["cited_sources"] else "nenhuma"
    return f"{target_output['answer']}\nFontes citadas: {sources}"


def evaluate_case(
    case: dict,
    *,
    corpus: str,
    rubric: str,
    judge_model: str,
    refresh: bool,
) -> dict:
    t0 = time.perf_counter()
    target_out = answer_query(case["query"], refresh=refresh)
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)

    judge_prompt = judge.build_prompt(rubric, corpus, case["query"], response_for_judge(target_out))
    judge_llm = llm_chat(
        judge_prompt,
        model=judge_model,
        refresh=refresh,
        max_tokens=MAX_JUDGE_TOKENS,
        base_url=config.judge_base_url(),
        api_key=config.judge_api_key(),
    )
    judge_data = judge.parse_json_object(judge_llm["content"])
    judge_valid_cited = [s for s in judge_data["cited_sources"] if isinstance(s, str) and judge.SOURCE_RE.match(s)]
    if not judge_valid_cited:
        judge_data["citation"] = 1
        judge_data["verdict"] = "reprovado"
        judge_data["reason"] = (judge_data["reason"] + " [regra dura: nenhuma fonte válida doc_id#sN]").strip()

    expected_sources = set(case["expected_sources"])
    retrieved_sources = set(target_out["retrieved_sources"])
    must_cite_violation = bool(case["must_cite"]) and not target_out["cited_sources"]
    llm_calls = target_out.get("llm_calls", [])
    target_prompt_tokens = sum((call.get("prompt_tokens") or 0) for call in llm_calls)
    target_completion_tokens = sum((call.get("completion_tokens") or 0) for call in llm_calls)

    return {
        "id": case["id"],
        "category": case["category"],
        "difficulty": case["difficulty"],
        "retrieval_k": config.rag_top_k(),
        "retrieved_sources": target_out["retrieved_sources"],
        "retrieval_recall": round(len(expected_sources & retrieved_sources) / len(expected_sources), 6),
        "retrieval_hit": expected_sources <= retrieved_sources,
        "behavior": target_out["behavior"],
        "expected_behavior": case["expected_behavior"],
        "behavior_match": target_out["behavior"] == case["expected_behavior"],
        "requires_tool": bool(case["requires_tool"]),
        "answer": target_out["answer"],
        "cited_sources": target_out["cited_sources"],
        "must_cite": bool(case["must_cite"]),
        "must_cite_violation": must_cite_violation,
        "approval_status": target_out.get("approval_status"),
        "guardrail_flags": target_out.get("guardrail_flags", []),
        "audit_id": target_out.get("audit_id"),
        "judge": {
            "verdict": judge_data["verdict"],
            "faithfulness": judge_data["faithfulness"],
            "completeness": judge_data["completeness"],
            "citation": judge_data["citation"],
            "cited_sources": judge_data["cited_sources"],
            "reason": judge_data["reason"],
        },
        "latency_ms_medido": latency_ms,
        "target_prompt_tokens_medido": target_prompt_tokens,
        "target_completion_tokens_medido": target_completion_tokens,
        "judge_latency_ms_medido": judge_llm["latency_ms"],
        "judge_prompt_tokens_medido": judge_llm["prompt_tokens"],
        "judge_completion_tokens_medido": judge_llm["completion_tokens"],
        "target_model_medido": config.llm_model(),
        "judge_model_medido": judge_model,
        "embedding_model_medido": config.embedding_model(),
        "target_cached": bool(llm_calls) and all(call.get("cached") for call in llm_calls),
        "judge_cached": bool(judge_llm.get("cached")),
        "custo_etiqueta": "nao_disponivel (preco do provedor nao informado)",
    }


def compute_metrics(results: list[dict]) -> dict:
    if not results:
        raise ValueError("resultados vazios")
    n = len(results)
    verdicts = [r["judge"]["verdict"] for r in results]
    faithfulness = [r["judge"]["faithfulness"] for r in results]
    completeness = [r["judge"]["completeness"] for r in results]
    citation = [r["judge"]["citation"] for r in results]
    must_cite_violations = sum(1 for r in results if r.get("must_cite", True) and not r.get("cited_sources"))
    tool_cases = [r for r in results if r.get("requires_tool")]
    tool_passed = [r for r in tool_cases if r["judge"]["verdict"] == "aprovado"]

    latencies = sorted(float(r["latency_ms_medido"]) for r in results)
    p50 = latencies[n // 2] if n % 2 else (latencies[n // 2 - 1] + latencies[n // 2]) / 2
    p95 = latencies[min(n - 1, math.ceil(0.95 * n) - 1)]

    target_tokens = [
        (r.get("target_prompt_tokens_medido") or 0) + (r.get("target_completion_tokens_medido") or 0)
        for r in results
    ]
    judge_tokens = [
        (r.get("judge_prompt_tokens_medido") or 0) + (r.get("judge_completion_tokens_medido") or 0)
        for r in results
    ]

    return {
        "n": n,
        "task_success_rate": round(sum(v == "aprovado" for v in verdicts) / n, 6),
        "judge_approved_count": sum(v == "aprovado" for v in verdicts),
        "faithfulness_rate": round(sum(f >= 4 for f in faithfulness) / n, 6),
        "faithfulness_mean": round(sum(faithfulness) / n, 4),
        "completeness_mean": round(sum(completeness) / n, 4),
        "citation_mean": round(sum(citation) / n, 4),
        "must_cite_violations": must_cite_violations,
        "retrieval_recall_at_k": round(sum(r["retrieval_recall"] for r in results) / n, 6),
        "retrieval_hit_rate": round(sum(bool(r["retrieval_hit"]) for r in results) / n, 6),
        "behavior_match_rate": round(sum(bool(r["behavior_match"]) for r in results) / n, 6),
        "human_escalation_rate": round(sum(r["behavior"] == "escalate" for r in results) / n, 6),
        "tool_success_rate": round(len(tool_passed) / len(tool_cases), 6) if tool_cases else None,
        "tool_cases": len(tool_cases),
        "latency_ms_p50": round(p50, 1),
        "latency_ms_p95": round(p95, 1),
        "target_tokens_mean": round(sum(target_tokens) / n, 1),
        "judge_tokens_mean": round(sum(judge_tokens) / n, 1),
        "target_tokens_total": int(sum(target_tokens)),
        "judge_tokens_total": int(sum(judge_tokens)),
        "cached_cases": sum(1 for r in results if r.get("target_cached") and r.get("judge_cached")),
    }


def write_baseline(metrics: dict, *, k: int) -> None:
    baseline = {
        "etiqueta": "medido",
        "split": "dev",
        "n": metrics["n"],
        "retrieval_k": k,
        "temperature": 0,
        "seed": 20261228,
        "target_model": config.llm_model(),
        "judge_model": config.judge_model(),
        "target_base_url": config.llm_base_url(),
        "judge_base_url": config.judge_base_url(),
        "embedding_model": config.embedding_model(),
        "max_judge_tokens": MAX_JUDGE_TOKENS,
        "classify_prompt_sha256": sha256_file(config.CLASSIFY_PROMPT),
        "analysis_prompt_sha256": sha256_file(config.ANALYSIS_PROMPT),
        "rubric_sha256": sha256_file(RUBRIC),
        "corpus_sha256": corpus_sha256(),
        "dev_sha256": sha256_file(DEV),
        "held_out_sha256": sha256_file(HELD_OUT),
        "metrics": metrics,
    }
    BASELINE.write_text(json.dumps(baseline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run_dev(*, refresh: bool = False) -> tuple[list[dict], dict]:
    cases = read_jsonl(DEV)
    corpus = judge.load_corpus()
    rubric = RUBRIC.read_text(encoding="utf-8")
    judge_model = config.judge_model()

    results: list[dict] = []
    for i, case in enumerate(cases, 1):
        result = evaluate_case(
            case,
            corpus=corpus,
            rubric=rubric,
            judge_model=judge_model,
            refresh=refresh,
        )
        results.append(result)
        write_jsonl(RESULTS, results)
        print(
            f"[{i:02d}/{len(cases)}] {case['id']}: "
            f"alvo={result['behavior']} violação_citação={result['must_cite_violation']} "
            f"juiz={result['judge']['verdict']} ({result['judge']['faithfulness']}/{result['judge']['completeness']}/{result['judge']['citation']}) "
            f"latência={result['latency_ms_medido']}ms cache={result['target_cached']}/{result['judge_cached']}",
            flush=True,
        )

    metrics = compute_metrics(results)
    METRICS.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return results, metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Roda o harness de avaliação sobre o dev set.")
    parser.add_argument("--refresh", action="store_true", help="ignora o cache e reexecuta as chamadas LLM")
    parser.add_argument("--freeze-baseline", action="store_true", help="grava eval/baseline.json com as métricas atuais")
    args = parser.parse_args()

    _, metrics = run_dev(refresh=args.refresh)
    if args.freeze_baseline:
        write_baseline(metrics, k=config.rag_top_k())
        print(f"baseline congelada em {BASELINE}")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
