"""Calcula Cohen's κ humano × juiz e gera eval/calibration_report.md.

Uso: python3 eval/calibrate.py
"""

from __future__ import annotations

import json
import math
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAL_DIR = ROOT / "dataset" / "eval" / "calibration"
HUMAN = CAL_DIR / "human_labels.jsonl"
JUDGE = CAL_DIR / "judge_labels.jsonl"
SAMPLE = CAL_DIR / "sample.jsonl"
REPORT = ROOT / "eval" / "calibration_report.md"

LABELS = ("aprovado", "reprovado")
DIMENSIONS = ("faithfulness", "completeness", "citation")
BOOTSTRAP_B = 2000
SEED = 20261228


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def cohen_kappa(a: list, b: list, weights: dict | None = None) -> float:
    """κ não ponderado (weights=None) ou weighted κ; `weights` são pesos de DESACORDO (0 na diagonal)."""
    assert len(a) == len(b) and a
    keys = sorted(set(a) | set(b))
    n = len(a)

    def disagreement(x, y):
        if weights is not None:
            return weights.get((x, y), 1.0)
        return 0.0 if x == y else 1.0

    po = sum(disagreement(x, y) for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum((ca[x] / n) * (cb[y] / n) * disagreement(x, y) for x in keys for y in keys)
    if pe == 0.0:
        return 1.0 if po == 0.0 else 0.0
    return 1.0 - po / pe


def linear_weights(values: list[int]) -> dict:
    """Pesos lineares de desacordo normalizados (0 para igual, 1 para extremo oposto)."""
    span = max(values) - min(values)
    return {(x, y): abs(x - y) / span for x in values for y in values}


def wilson_ci(hits: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p = hits / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, center - margin), min(1.0, center + margin)


def bootstrap_kappa_ci(
    a: list, b: list, b_samples: int = BOOTSTRAP_B, seed: int = SEED, weights: dict | None = None
) -> tuple[float, float]:
    rng = random.Random(seed)
    n = len(a)
    values = []
    for _ in range(b_samples):
        idx = [rng.randrange(n) for _ in range(n)]
        values.append(cohen_kappa([a[i] for i in idx], [b[i] for i in idx], weights=weights))
    values.sort()
    lo = values[int(0.025 * b_samples)]
    hi = values[int(0.975 * b_samples) - 1]
    return lo, hi


def band(k: float) -> tuple[str, str]:
    if k >= 0.6:
        return "JUIZ APROVADO", "κ ≥ 0,6: veredito do juiz pode servir de evidência nas métricas de avaliação."
    if k >= 0.4:
        return "INCONCLUSIVO", "0,4 ≤ κ < 0,6: não usar o juiz como evidência; refinar rubric e recalibrar, registrando o número."
    return "JUIZ REPROVADO", "κ < 0,4: juiz reprovou — isso também é resultado; a regressão segue com checagens determinísticas (must_cite, comportamento esperado e comparação com a resposta de referência)."


def main() -> None:
    human = {r["id"]: r for r in read_jsonl(HUMAN)}
    judge = {r["id"]: r for r in read_jsonl(JUDGE)}
    sample_ids = [r["id"] for r in read_jsonl(SAMPLE)]
    assert len(sample_ids) == 30 and len(human) == 30 and len(judge) == 30
    assert set(human) == set(judge) == set(sample_ids), "IDs de humano, juiz e amostra divergem"

    h = [human[cid]["verdict"] for cid in sample_ids]
    j = [judge[cid]["verdict"] for cid in sample_ids]
    k = cohen_kappa(h, j)
    k_lo, k_hi = bootstrap_kappa_ci(h, j)
    hits = sum(x == y for x, y in zip(h, j))
    agree = hits / len(sample_ids)
    agr_lo, agr_hi = wilson_ci(hits, len(sample_ids))
    status, action = band(k)

    tp = sum(x == "aprovado" and y == "aprovado" for x, y in zip(h, j))
    fp = sum(x == "reprovado" and y == "aprovado" for x, y in zip(h, j))
    fn = sum(x == "aprovado" and y == "reprovado" for x, y in zip(h, j))
    tn = sum(x == "reprovado" and y == "reprovado" for x, y in zip(h, j))

    weighted = {}
    for dim in DIMENSIONS:
        hv = [human[cid][dim] for cid in sample_ids]
        jv = [judge[cid][dim] for cid in sample_ids]
        wk = cohen_kappa(hv, jv, weights=linear_weights(list(range(1, 6))))
        wlo, whi = bootstrap_kappa_ci(hv, jv, weights=linear_weights(list(range(1, 6))))
        weighted[dim] = (wk, wlo, whi)

    disagreements = [
        (cid, human[cid]["verdict"], judge[cid]["verdict"], judge[cid]["reason"])
        for cid in sample_ids if human[cid]["verdict"] != judge[cid]["verdict"]
    ]
    hard_failures = sum(
        1 for cid in sample_ids
        if not any("s" in s and "#" in s for s in judge[cid]["cited_sources"])
        and judge[cid]["verdict"] != "reprovado"
    )
    latencies = [judge[cid]["latency_ms_medido"] for cid in sample_ids]
    tokens = [judge[cid]["prompt_tokens_medido"] + judge[cid]["completion_tokens_medido"] for cid in sample_ids]

    lines = [
        "# Relatório de Calibração do Juiz",
        "",
        "> Fonte: `dataset/eval/calibration/human_labels.jsonl` × `judge_labels.jsonl` (30 casos do `dev.jsonl`, `held_out.jsonl` intocado). Rubric em `eval/rubric.md`; parâmetros em `eval/calibration_manifest.md`.",
        "",
        "## Resultado principal (medido)",
        "",
        "| Métrica | Valor | Etiqueta |",
        "|:--|:--|:--|",
        f"| **Cohen's κ binário (humano × juiz)** | **{k:.3f}** | medido |",
        f"| IC 95% do κ (bootstrap B={BOOTSTRAP_B}, seed={SEED}) | [{k_lo:.3f}, {k_hi:.3f}] | estimado |",
        f"| Concordância binária | {hits}/30 = {agree:.1%} | medido |",
        f"| IC 95% da concordância (Wilson) | [{agr_lo:.1%}, {agr_hi:.1%}] | estimado |",
        f"| Divergências | {len(disagreements)}/30 | medido |",
        f"| Violações da regra dura `must_cite` pelo juiz | {hard_failures} | medido |",
        f"| Latência mediana do juiz | {sorted(latencies)[len(latencies)//2]} ms | medido |",
        f"| Tokens totais (prompt + completion) | {sum(tokens)} | medido |",
        "",
        "## Decisão",
        "",
        f"**{status}** — {action}",
        "",
        "Critérios de decisão: κ ≥ 0,6 aprovado · 0,4 ≤ κ < 0,6 inconclusivo · κ < 0,4 juiz reprovou (também é resultado).",
        "",
        "## Weighted κ por dimensão (1–5, pesos lineares)",
        "",
        "| Dimensão | weighted κ | IC 95% (estimado) |",
        "|:--|:--|:--|",
    ]
    for dim, (wk, wlo, whi) in weighted.items():
        lines.append(f"| {dim} | {wk:.3f} | [{wlo:.3f}, {whi:.3f}] |")

    lines += [
        "",
        "## Matriz de confusão (medido)",
        "",
        "| | Juiz: aprovado | Juiz: reprovado |",
        "|:--|:--:|:--:|",
        f"| Humano: aprovado | TP = {tp} | FN = {fn} |",
        f"| Humano: reprovado | FP = {fp} | TN = {tn} |",
        "",
        f"Prevalência de aprovados: {h.count('aprovado')}/30 (humano) · {j.count('aprovado')}/30 (juiz).",
        "",
        "## Divergências",
        "",
    ]
    if disagreements:
        for cid, hv, jv, reason in disagreements:
            lines.append(f"- **{cid}**: humano = `{hv}` · juiz = `{jv}` — {reason}")
    else:
        lines.append("- Nenhuma divergência.")

    lines += [
        "",
        "## Proveniência e limites",
        "",
        "- **Rótulos de referência (premissa / rascunho autoral):** as 30 notas em `human_labels.jsonl` foram escritas seguindo `eval/rubric.md`, mas **ainda não conferidas manualmente uma a uma**. Para que o número seja estritamente *humano × juiz*, revisar os 30 rótulos e rerodar `python3 eval/calibrate.py`.",
        "- **Candidatas (premissa):** 30 respostas controladas/sintéticas construídas a partir do `dev.jsonl`, com 14 aprovadas e 16 reprovadas para balancear prevalência e evitar κ deprimido por desequilíbrio de classe.",
        "- **Medido:** κ, concordância, matriz de confusão, notas, tokens e latência.",
        "- **Estimado:** intervalos bootstrap/Wilson reportados acima.",
        "- **Custo em USD:** `nao_disponivel` — o provedor não informou preço neste ambiente; o custo por tarefa fica registrado em tokens e latência.",
        "",
        "## Reprodução",
        "",
        "```bash",
        "python3 eval/select_calibration.py",
        "EVAL_LLM_MODEL=qwen4-35b-a3b-abliterated python3 eval/judge.py",
        "python3 eval/calibrate.py",
        "make validate-golden && make test",
        "```",
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"κ={k:.3f} [{k_lo:.3f}, {k_hi:.3f}] concordância={agree:.1%} -> {status} ({len(disagreements)} divergências)")
    print(f"relatório: {REPORT}")


if __name__ == "__main__":
    main()
