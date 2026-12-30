"""Cliente LLM compatível com OpenAI (usado pelos agentes LangGraph e pelo harness) com cache."""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from app import config

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / ".cache" / "llm"
TEMPERATURE = 0
SEED = 20261228


def _cache_key(prompt: str, model: str, max_tokens: int, temperature: int, seed: int, base_url: str) -> str:
    payload = json.dumps(
        {
            "prompt": prompt,
            "model": model,
            "temperature": temperature,
            "seed": seed,
            "max_tokens": max_tokens,
            "base_url": base_url,
        },
        ensure_ascii=False,
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _call_api(
    prompt: str, *, model: str, max_tokens: int, temperature: int, seed: int, base_url: str, api_key: str
) -> dict:
    url = base_url.rstrip("/") + "/chat/completions"
    body = json.dumps(
        {
            "model": model,
            "temperature": temperature,
            "seed": seed,
            "max_tokens": max_tokens,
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
            usage = payload.get("usage", {})
            return {
                "content": payload["choices"][0]["message"]["content"],
                "latency_ms": round((time.perf_counter() - t0) * 1000),
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "attempt": attempt + 1,
            }
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, json.JSONDecodeError) as exc:
            last_err = exc
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"falha do LLM após 3 tentativas: {last_err}") from last_err


def chat(
    prompt: str,
    *,
    model: str | None = None,
    refresh: bool = False,
    max_tokens: int = 1500,
    temperature: int = TEMPERATURE,
    seed: int = SEED,
    base_url: str | None = None,
    api_key: str | None = None,
) -> dict:
    model = model or config.llm_model()
    base_url = base_url or config.llm_base_url()
    api_key = api_key or config.llm_api_key()
    key = _cache_key(prompt, model, max_tokens, temperature, seed, base_url)
    path = CACHE_DIR / f"{key}.json"
    if path.exists() and not refresh:
        cached = json.loads(path.read_text(encoding="utf-8"))
        cached["cached"] = True
        return cached

    result = _call_api(
        prompt,
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        seed=seed,
        base_url=base_url,
        api_key=api_key,
    )
    result.update(
        {
            "model": model,
            "base_url": base_url,
            "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
            "cached": False,
        }
    )
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result
