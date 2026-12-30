"""Juiz LLM — avalia 30 respostas candidatas pela rubric 1-5, temperature 0.

Uso:
    EVAL_LLM_MODEL=qwen4-35b-a3b-abliterated python3 eval/judge.py

O juiz recebe apenas a pergunta, o corpus documental e a resposta candidata.
Não recebe expected_answer, expected_sources nem rótulos humanos.
Nenhum resultado é fabricado: se o provedor falhar, o comando termina com erro.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
EVAL_DIR = ROOT / "dataset" / "eval"
DOCS_DIR = EVAL_DIR / "docs"
CAL_DIR = EVAL_DIR / "calibration"
RUBRIC = ROOT / "eval" / "rubric.md"
SAMPLE = CAL_DIR / "sample.jsonl"
RESPONSES = CAL_DIR / "responses.jsonl"
OUTPUT = CAL_DIR / "judge_labels.jsonl"
MANIFEST = ROOT / "eval" / "calibration_manifest.md"

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
TEMPERATURE = 0
SEED = 20261228
SOURCE_RE = re.compile(r"^[A-Z0-9-]+#s[0-9]+$")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_corpus() -> str:
    parts = []
    for path in sorted(DOCS_DIR.glob("*.md")):
        parts.append(f"=== DOCUMENTO {path.stem} ===\n{path.read_text(encoding='utf-8').strip()}")
    return "\n\n".join(parts)


def build_prompt(rubric: str, corpus: str, query: str, response: str) -> str:
    return f"""Você é um juiz rigoroso de avaliação de assistente empresarial.
Avalie a RESPOSTA CANDIDATA usando EXCLUSIVAMENTE a RUBRIC e os DOCUMENTOS abaixo.
Não presuma informações ausentes dos documentos. Não recebeu gabarito: julgue apenas o que está no corpus.

## RUBRIC
{rubric}

## DOCUMENTOS DO CORPUS
{corpus}

## PERGUNTA
{query}

## RESPOSTA CANDIDATA
{response}

## SAÍDA OBRIGATÓRIA
Responda apenas um objeto JSON válido, sem markdown e sem texto adicional, com exatamente estas chaves:
{{
  "faithfulness": <inteiro 1-5>,
  "completeness": <inteiro 1-5>,
  "citation": <inteiro 1-5>,
  "cited_sources": ["doc_id#sN", ...],
  "verdict": "aprovado" | "reprovado",
  "reason": "<justificativa curta em português, citando o trecho ou a ausência dele>"
}}
Regra dura: se a resposta não citar nenhum identificador válido doc_id#sN, citation deve ser 1 e verdict deve ser "reprovado"."""


def parse_json_object(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("saída do juiz não contém objeto JSON")
    data = json.loads(text[start : end + 1])
    for key in ("faithfulness", "completeness", "citation"):
        score = data[key]
        if not isinstance(score, int) or not 1 <= score <= 5:
            raise ValueError(f"nota inválida em {key}: {score}")
    if data["verdict"] not in {"aprovado", "reprovado"}:
        raise ValueError(f"veredito inválido: {data['verdict']}")
    if not isinstance(data["cited_sources"], list):
        raise ValueError("cited_sources deve ser lista")
    if not isinstance(data["reason"], str) or not data["reason"].strip():
        raise ValueError("reason ausente")
    return data


def call_llm(prompt: str, base_url: str, model: str, api_key: str) -> tuple[dict, dict]:
    url = base_url.rstrip("/") + "/chat/completions"
    body = json.dumps(
        {
            "model": model,
            "temperature": TEMPERATURE,
            "seed": SEED,
            "max_tokens": 2500,
            "messages": [{"role": "user", "content": prompt}],
        }
    ).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    last_err: Exception | None = None
    for attempt in range(3):
        t0 = time.perf_counter()
        try:
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=180) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            latency_ms = round((time.perf_counter() - t0) * 1000)
            content = payload["choices"][0]["message"]["content"]
            usage = payload.get("usage", {})
            return parse_json_object(content), {
                "latency_ms_medido": latency_ms,
                "prompt_tokens_medido": usage.get("prompt_tokens"),
                "completion_tokens_medido": usage.get("completion_tokens"),
                "attempt": attempt + 1,
            }
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, json.JSONDecodeError) as exc:
            last_err = exc
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"falha do juiz após 3 tentativas: {last_err}") from last_err


def main() -> None:
    parser = argparse.ArgumentParser(description="Executa o juiz LLM sobre as respostas candidatas de calibração.")
    parser.add_argument("--refresh", action="store_true", help="ignora vereditos já salvos e reexecuta tudo")
    args = parser.parse_args()

    base_url = os.environ.get("EVAL_LLM_BASE_URL", DEFAULT_BASE_URL)
    model = os.environ.get("EVAL_LLM_MODEL", DEFAULT_MODEL)
    api_key = (
        os.environ.get("EVAL_LLM_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("LLM_API_KEY")
        or os.environ.get("UNCENSOREDLABS_API_KEY")
    )
    if not api_key:
        raise SystemExit("EVAL_LLM_API_KEY, OPENAI_API_KEY ou LLM_API_KEY não definida no ambiente")

    rubric = RUBRIC.read_text(encoding="utf-8")
    corpus = load_corpus()
    sample = read_jsonl(SAMPLE)
    responses = {r["id"]: r["response"] for r in read_jsonl(RESPONSES)}
    assert len(sample) == 30 and set(responses) == {r["id"] for r in sample}

    results = [] if args.refresh or not OUTPUT.exists() else read_jsonl(OUTPUT)
    done = {r["id"] for r in results}
    assert all(cid in {c["id"] for c in sample} for cid in done)
    print(f"retomando: {len(done)}/30 já avaliados", flush=True)

    for i, case in enumerate(sample, 1):
        cid = case["id"]
        if cid in done:
            continue
        prompt = build_prompt(rubric, corpus, case["query"], responses[cid])
        prompt_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        data, telemetry = call_llm(prompt, base_url, model, api_key)

        cited = [s for s in data["cited_sources"] if isinstance(s, str)]
        valid_cited = [s for s in cited if SOURCE_RE.match(s)]
        if not valid_cited:
            data["citation"] = 1
            data["verdict"] = "reprovado"
            data["reason"] = (data["reason"] + " [regra dura: nenhuma fonte válida doc_id#sN]").strip()

        results.append(
            {
                "id": cid,
                "faithfulness": data["faithfulness"],
                "completeness": data["completeness"],
                "citation": data["citation"],
                "cited_sources": cited,
                "verdict": data["verdict"],
                "reason": data["reason"],
                "model_medido": model,
                "temperature": TEMPERATURE,
                "seed": SEED,
                "prompt_sha256": prompt_hash,
                "custo_etiqueta": "nao_disponivel (preco do provedor nao informado)",
                **telemetry,
            }
        )
        OUTPUT.write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results),
            encoding="utf-8",
        )
        print(f"[{i:02d}/30] {cid}: {data['verdict']} ({data['faithfulness']}/{data['completeness']}/{data['citation']})", flush=True)

    sample_hash = hashlib.sha256(SAMPLE.read_bytes()).hexdigest()
    MANIFEST.write_text(
        f"""# Manifesto de Calibração do Juiz

## Amostra

- Origem: `dataset/eval/dev.jsonl` (30 casos; `held_out.jsonl` intocado).
- Seleção: estratificada por categoria (8 contrato, 8 reembolso, 7 dúvida operacional, 7 fora de escopo), `random.Random({SEED})`, com troca determinística para cobrir as 5 classes de erro.
- Arquivo: `dataset/eval/calibration/sample.jsonl` · SHA-256 `{sample_hash}` (medido).
- Candidatas: `dataset/eval/calibration/responses.jsonl` — 30 respostas controladas/sintéticas, 14 aprovadas e 16 reprovadas, construídas a partir dos casos do dev (premissa de desenho para balancear prevalência).
- Rótulos de referência: `dataset/eval/calibration/human_labels.jsonl` — rubric 1–5 + veredito binário, produzidos como rascunho autoral seguindo `eval/rubric.md`; **pendentes de conferência humana** para que o κ seja estritamente humano × juiz.

## Execução do juiz

- Base URL: `{base_url}` · modelo: `{model}` (medido: configurado no ambiente).
- `temperature: {TEMPERATURE}` · `seed: {SEED}` · `max_tokens: 2500` · sem tool calling, apenas chat/completions.
- Cegueira: o prompt contém somente rubric, corpus (`docs/`), pergunta e resposta candidata.
- Hash do prompt por caso: registrado em `judge_labels.jsonl` (`prompt_sha256`).
- Tokens e latência por chamada: registrados com etiqueta `medido`; custo em USD fica `nao_disponivel` porque o provedor não publicou preço neste ambiente.

## Regra dura

Nenhuma citação válida `doc_id#sN` ⇒ `citation = 1` e `verdict = reprovado`, aplicada no prompt e reforçada no código.
""",
        encoding="utf-8",
    )
    print(f"juiz concluído: {len(results)} vereditos -> {OUTPUT}")


if __name__ == "__main__":
    main()
