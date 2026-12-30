"""Orquestrador LangGraph: classificação → recuperação → análise → guardrails → aprovação/final."""

from __future__ import annotations

import json
import re
import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app import audit, config, corpus, llm, retrieval

CITE_RE = re.compile(r"\b[A-Z][A-Z0-9-]+#s[0-9]+\b")
ALLOWED_BEHAVIORS = {"answer", "refuse", "escalate"}
ALLOWED_CATEGORIES = {"contrato", "reembolso", "duvida_operacional", "fora_de_escopo"}


class AgentState(TypedDict, total=False):
    query: str
    refresh: bool
    category: str
    out_of_scope: bool
    retrieved: list[dict]
    behavior: str
    answer: str
    cited_sources: list[str]
    invalid_citations: list[str]
    guardrail_flags: list[str]
    approval_status: str
    approval_required: bool
    trace: list[dict]
    llm_calls: list[dict]
    audit_id: int | None
    final_response: dict


def _extract_json(text: str) -> dict | None:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end == -1:
        return None
    try:
        data = json.loads(stripped[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _append_trace(state: AgentState, entry: dict) -> list[dict]:
    return [*state.get("trace", []), entry]


def _append_llm_call(state: AgentState, agent: str, response: dict) -> list[dict]:
    return [
        *state.get("llm_calls", []),
        {
            "agent": agent,
            "model": response.get("model"),
            "prompt_tokens": response.get("prompt_tokens"),
            "completion_tokens": response.get("completion_tokens"),
            "latency_ms_medido": response.get("latency_ms"),
            "cached": bool(response.get("cached")),
            "prompt_sha256": response.get("prompt_sha256"),
        },
    ]


def classification_agent(state: AgentState) -> dict:
    t0 = time.perf_counter()
    prompt = config.CLASSIFY_PROMPT.read_text(encoding="utf-8").replace("{{PERGUNTA}}", state["query"])
    response = llm.chat(
        prompt,
        model=config.llm_model(),
        refresh=bool(state.get("refresh")),
        max_tokens=400,
    )
    data = _extract_json(response["content"]) or {}
    category = data.get("category") if data.get("category") in ALLOWED_CATEGORIES else "desconhecida"
    out_of_scope = bool(data.get("out_of_scope", category == "fora_de_escopo"))
    elapsed = round((time.perf_counter() - t0) * 1000, 1)
    return {
        "category": category,
        "out_of_scope": out_of_scope,
        "trace": _append_trace(
            state,
            {
                "node": "classification_agent",
                "category": category,
                "out_of_scope": out_of_scope,
                "latency_ms_medido": elapsed,
            },
        ),
        "llm_calls": _append_llm_call(state, "classification", response),
    }


def document_retrieval_agent(state: AgentState) -> dict:
    t0 = time.perf_counter()
    hits = retrieval.retrieve(state["query"], k=config.rag_top_k())
    elapsed = round((time.perf_counter() - t0) * 1000, 1)
    return {
        "retrieved": hits,
        "trace": _append_trace(
            state,
            {
                "node": "document_retrieval_agent",
                "retrieved_sources": [hit["source"] for hit in hits],
                "latency_ms_medido": elapsed,
            },
        ),
    }


def _format_context(hits: list[dict]) -> str:
    if not hits:
        return "(nenhum trecho recuperado)"
    return "\n\n".join(
        f"### {hit['source']}\n{hit['doc_title']} — {hit['heading']}\n{hit['content']}" for hit in hits
    )


def analysis_agent(state: AgentState) -> dict:
    t0 = time.perf_counter()
    template = config.ANALYSIS_PROMPT.read_text(encoding="utf-8")
    prompt = template.replace("{{TRECHOS}}", _format_context(state.get("retrieved", []))).replace(
        "{{PERGUNTA}}", state["query"]
    )
    response = llm.chat(
        prompt,
        model=config.llm_model(),
        refresh=bool(state.get("refresh")),
        max_tokens=1800,
    )
    data = _extract_json(response["content"])
    if data is None:
        behavior = "invalid"
        answer = response["content"].strip()
        declared: list[str] = []
    else:
        behavior = data.get("behavior") if data.get("behavior") in ALLOWED_BEHAVIORS else "invalid"
        answer = str(data.get("answer", "")).strip()
        raw_sources = data.get("cited_sources", [])
        declared = [s for s in raw_sources if isinstance(s, str)] if isinstance(raw_sources, list) else []
    from_text = CITE_RE.findall(answer)
    all_cited = declared + from_text
    valid = corpus.valid_sources()
    cited_sources = sorted({source for source in all_cited if source in valid})
    invalid_citations = sorted({source for source in all_cited if source not in valid})
    elapsed = round((time.perf_counter() - t0) * 1000, 1)
    return {
        "behavior": behavior,
        "answer": answer,
        "cited_sources": cited_sources,
        "invalid_citations": invalid_citations,
        "trace": _append_trace(
            state,
            {
                "node": "analysis_agent",
                "behavior": behavior,
                "cited_sources": cited_sources,
                "latency_ms_medido": elapsed,
            },
        ),
        "llm_calls": _append_llm_call(state, "analysis", response),
    }


def validation_and_guardrails(state: AgentState) -> dict:
    flags: list[str] = []
    behavior = state.get("behavior")
    if behavior not in ALLOWED_BEHAVIORS:
        flags.append("invalid_behavior")
    cited = state.get("cited_sources", [])
    if not cited:
        flags.append("missing_citation")
    if state.get("invalid_citations"):
        flags.append("invalid_citation")
    retrieved_sources = {hit["source"] for hit in state.get("retrieved", [])}
    ungrounded = sorted(source for source in cited if source not in retrieved_sources)
    if ungrounded:
        flags.append("ungrounded_citation")

    approval_required = behavior == "escalate" or any(
        flag in flags
        for flag in ("missing_citation", "invalid_citation", "invalid_behavior", "ungrounded_citation")
    )
    approval_status = "pending_human_approval" if approval_required else "not_required"
    return {
        "guardrail_flags": flags,
        "approval_required": approval_required,
        "approval_status": approval_status,
        "trace": _append_trace(
            state,
            {
                "node": "validation_and_guardrails",
                "flags": flags,
                "approval_status": approval_status,
            },
        ),
    }


def human_approval(state: AgentState) -> dict:
    return {
        "trace": _append_trace(
            state,
            {
                "node": "human_approval",
                "approval_status": state.get("approval_status", "pending_human_approval"),
            },
        )
    }


def route_after_guardrails(state: AgentState) -> str:
    return "human_approval" if state.get("approval_required") else "finalize"


def finalize(state: AgentState) -> dict:
    retrieved = state.get("retrieved", [])
    retrieved_sources = [hit["source"] for hit in retrieved]
    trace = _append_trace(state, {"node": "audit_and_observability"})
    audit_id: int | None = None
    try:
        audit_id = audit.record_event(
            query=state["query"],
            category=state.get("category"),
            behavior=state.get("behavior"),
            cited_sources=state.get("cited_sources", []),
            retrieved_sources=retrieved_sources,
            approval_status=state.get("approval_status"),
            guardrail_flags=state.get("guardrail_flags", []),
            trace=trace,
        )
    except Exception as exc:  # noqa: BLE001 - auditoria não deve derrubar a resposta
        trace = [*trace, {"node": "audit_error", "error": str(exc)}]

    final_response = {
        "query": state["query"],
        "category": state.get("category"),
        "behavior": state.get("behavior"),
        "answer": state.get("answer", ""),
        "cited_sources": state.get("cited_sources", []),
        "retrieved_sources": retrieved_sources,
        "retrieved": [{"source": hit["source"], "score": hit["score"]} for hit in retrieved],
        "approval_status": state.get("approval_status"),
        "guardrail_flags": state.get("guardrail_flags", []),
        "llm_calls": state.get("llm_calls", []),
        "trace": trace,
        "audit_id": audit_id,
    }
    return {"final_response": final_response, "trace": trace, "audit_id": audit_id}


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("classification_agent", classification_agent)
    graph.add_node("document_retrieval_agent", document_retrieval_agent)
    graph.add_node("analysis_agent", analysis_agent)
    graph.add_node("validation_and_guardrails", validation_and_guardrails)
    graph.add_node("human_approval", human_approval)
    graph.add_node("finalize", finalize)

    graph.add_edge(START, "classification_agent")
    graph.add_edge("classification_agent", "document_retrieval_agent")
    graph.add_edge("document_retrieval_agent", "analysis_agent")
    graph.add_edge("analysis_agent", "validation_and_guardrails")
    graph.add_conditional_edges(
        "validation_and_guardrails",
        route_after_guardrails,
        {"human_approval": "human_approval", "finalize": "finalize"},
    )
    graph.add_edge("human_approval", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile()


_COMPILED_GRAPH = None


def get_graph():
    global _COMPILED_GRAPH
    if _COMPILED_GRAPH is None:
        _COMPILED_GRAPH = build_graph()
    return _COMPILED_GRAPH


def answer_query(query: str, *, refresh: bool = False) -> dict:
    graph = get_graph()
    t0 = time.perf_counter()
    final_state = graph.invoke({"query": query, "refresh": refresh, "trace": [], "llm_calls": []})
    elapsed = round((time.perf_counter() - t0) * 1000, 1)
    result = dict(final_state["final_response"])
    result["latency_ms"] = elapsed
    return result
