"""问答状态图：guard → route → retrieve → generate → finish。

用 LangGraph 串联，节点保持无副作用（只读库 + 生成 Answer），
便于 SSE 在节点边界下发 route / evidence / token / citation / done。
"""

from __future__ import annotations

import logging
import time
from typing import Any, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, StateGraph
from sqlalchemy.orm import Session

from app.ingest.analyte import AnalyteDict
from app.qa import guard
from app.qa.generate import (
    StreamedGeneration,
    generate_narrative,
    generate_narrative_stream,
)
from app.qa.service import (
    DISCLAIMER,
    Answer,
    Citation,
    _add_chunk_citation,
    _doc_title,
    _fill_member_names,
    _mark_unconfirmed,
    _note,
    _refusal,
    _structured_answer,
    _template_narrative,
    _trace,
)
from app.retrieve.search import hybrid_hits, lab_rows, rerank_pass
from app.settings.service import load_config
from app.store.models import Member

logger = logging.getLogger(__name__)


class AskState(TypedDict, total=False):
    question: str
    member_ids: list[str]
    member_names: dict[str, str]
    scope: str
    started: float
    answer: Answer | None
    hits: list[Any]
    preview: list[Citation]
    degradations: list[str]
    used_rerank: bool


def _no_answer(message: str, note: str | None = None) -> Answer:
    return Answer(intent="no_answer", answer=message, note=note, degraded=bool(note))


NOT_FOUND = "档案里没有找到相关资料。可以先导入对应的体检报告或化验单，再问一次。"


def build_graph(db: Session, member: Member, *, streaming: bool = False):
    """组状态图。streaming=True 时生成节点走模型流并向上层推 token/reset 事件。"""

    def _emit(payload: dict) -> None:
        """把自定义事件推给 stream_ask；非流式调用（run_ask）没有 writer，静默跳过。"""
        if not streaming:
            return
        try:
            get_stream_writer()(payload)
        except Exception:  # noqa: BLE001 — writer 只在 graph.stream 上下文里可用
            logger.debug("stream writer unavailable")
    def node_guard(state: AskState) -> dict:
        blocked = guard.check(state["question"])
        if blocked is None:
            return {}
        return {"answer": _refusal(blocked, state["question"])}

    def node_route(state: AskState) -> dict:
        dictionary = AnalyteDict.load(db)
        analytes = dictionary.find_question_analytes(state["question"])
        if not analytes:
            return {}
        rows = lab_rows(
            db,
            member.household_id,
            None,
            [item.id for item in analytes],
            member_ids=state["member_ids"],
        )
        if rows:
            return {
                "answer": _structured_answer(
                    db, rows, state["member_names"], scope=state["scope"]
                )
            }
        names = "、".join(item.name_cn for item in analytes)
        return {
            "answer": _no_answer(
                f"档案里没有找到「{names}」的指标记录。可以先补充上传对应的化验单，再问一次。"
            )
        }

    def node_retrieve(state: AskState) -> dict:
        cfg = load_config(db, member.household_id)
        result = hybrid_hits(
            db,
            member.household_id,
            None,
            state["question"],
            config=cfg,
            member_ids=state["member_ids"],
        )
        candidates = result.hits
        used_rerank = False
        if cfg.values.rerank.enabled:
            reranked = rerank_pass(
                candidates,
                state["question"],
                config=cfg,
                top_n=cfg.values.rerank.top_n,
                candidate_k=cfg.values.rerank.candidate_k,
            )
            if reranked is not None:
                candidates = reranked
                used_rerank = True
            else:
                result.degradations.append("rerank")
        if used_rerank:
            hits = candidates
        else:
            lexical_ids = {hit.chunk.id for hit in result.lexical}
            hits = [hit for hit in candidates if hit.chunk.id in lexical_ids]
        hits = hits[: cfg.values.retrieval.final_k]

        # 检索后二次校验成员范围，防 SQL 漏写或未来缓存串号。
        allowed = set(state["member_ids"])
        hit_ids = [hit.chunk.member_id for hit in hits]
        if any(member_id not in allowed for member_id in hit_ids):
            hits = [hit for hit in hits if hit.chunk.member_id in allowed]

        preview = [
            _add_chunk_citation(hit, f"S{index}", state["member_names"])
            for index, hit in enumerate(hits, start=1)
        ]
        return {
            "hits": hits,
            "preview": preview,
            "degradations": list(result.degradations),
            "used_rerank": used_rerank,
        }

    def _correct(streamed: str, text: str) -> None:
        """流式正文与校验后正文不一致时纠正前端：已下发过就 reset，没下发过分块补发。"""
        if not streaming:
            return
        if streamed.strip() == text.strip():
            return
        if not streamed:
            for chunk in _chunks(text):
                _emit({"type": "token", "text": chunk})
            return
        _emit({"type": "reset", "text": text})

    def node_generate(state: AskState) -> dict:
        hits = state.get("hits", [])
        degradations = list(state.get("degradations", []))
        if not hits:
            answer = _no_answer(NOT_FOUND, _note(degradations))
            _correct("", answer.answer)
            return {"answer": answer}
        cfg = load_config(db, member.household_id)
        streamed = ""
        if streaming:
            outcome: StreamedGeneration | None = None
            for kind, payload in generate_narrative_stream(
                db, state["question"], hits, config=cfg
            ):
                if kind == "token":
                    streamed += str(payload)
                    _emit({"type": "token", "text": payload})
                else:
                    outcome = payload
            generated = outcome.generated if outcome is not None else None
        else:
            generated = generate_narrative(db, state["question"], hits, config=cfg)
        if generated is not None and not generated.sufficient:
            answer = _no_answer(NOT_FOUND, _note(degradations))
            _correct(streamed, answer.answer)
            return {"answer": answer}
        if generated is not None:
            cache: dict[str, str] = {}
            citations = [
                Citation(
                    handle=item.handle,
                    kind="chunk",
                    document_id=item.document_id,
                    page_no=item.page_no,
                    bbox=item.bbox,
                    title=_doc_title(db, item.document_id, cache),
                    snippet=item.snippet,
                )
                for item in generated.citations
            ]
            _fill_member_names(db, citations, state["member_names"])
            unconfirmed = _mark_unconfirmed(db, citations)
            _correct(streamed, generated.answer_md)
            return {
                "answer": Answer(
                    intent="narrative",
                    answer=generated.answer_md + DISCLAIMER,
                    citations=citations,
                    note=_note(degradations, unconfirmed),
                    degraded=bool(degradations),
                )
            }
        degradations.append("llm")
        answer = _template_narrative(db, hits, state["member_names"], state["scope"])
        unconfirmed = _mark_unconfirmed(db, answer.citations)
        answer.note = _note(degradations, unconfirmed)
        _correct(streamed, answer.answer)
        return {"answer": answer, "degradations": degradations}

    def node_finish(state: AskState) -> dict:
        answer = state.get("answer") or _no_answer("档案里没有找到相关资料。")
        answer.member_scope = state["scope"]
        if not answer.trace:
            answer.trace = _trace(
                list(state.get("hits", [])),
                list(state.get("degradations", [])),
                bool(state.get("used_rerank")),
            )
        answer.latency_ms = int((time.perf_counter() - state["started"]) * 1000)
        return {"answer": answer}

    def after_node(next_node: str):
        def route(state: AskState) -> str:
            return "finish" if state.get("answer") is not None else next_node

        return route

    graph = StateGraph(AskState)
    graph.add_node("guard", node_guard)
    graph.add_node("route", node_route)
    graph.add_node("retrieve", node_retrieve)
    graph.add_node("generate", node_generate)
    graph.add_node("finish", node_finish)
    graph.set_entry_point("guard")
    graph.add_conditional_edges(
        "guard", after_node("route"), {"finish": "finish", "route": "route"}
    )
    graph.add_conditional_edges(
        "route", after_node("retrieve"), {"finish": "finish", "retrieve": "retrieve"}
    )
    graph.add_edge("retrieve", "generate")
    graph.add_edge("generate", "finish")
    graph.add_edge("finish", END)
    return graph.compile()


def initial_state(
    question: str,
    member_ids: list[str],
    member_names: dict[str, str],
    scope: str,
) -> AskState:
    return {
        "question": question,
        "member_ids": member_ids,
        "member_names": member_names,
        "scope": scope,
        "started": time.perf_counter(),
        "degradations": [],
    }


def run_ask(
    db: Session,
    member: Member,
    question: str,
    *,
    members: list[Member] | None = None,
    member_scope: str = "self",
) -> Answer:
    scope_members = members or [member]
    scope = "all" if member_scope == "all" else "self"
    graph = build_graph(db, member)
    result = graph.invoke(
        initial_state(
            question.strip(),
            [item.id for item in scope_members],
            {item.id: item.name for item in scope_members},
            scope,
        )
    )
    answer = result.get("answer")
    assert isinstance(answer, Answer)
    return answer


def stream_ask(
    db: Session,
    member: Member,
    question: str,
    *,
    members: list[Member] | None = None,
    member_scope: str = "self",
):
    """按节点产出 SSE 事件；最后返回完整 Answer 供调用方落库。

    生成节点把模型分片解出的正文通过 custom 流推上来，这里转成 token 事件；
    校验把已下发正文改掉了就下发 reset 覆盖（见 _correct）。
    """
    scope_members = members or [member]
    scope = "all" if member_scope == "all" else "self"
    graph = build_graph(db, member, streaming=True)
    state = initial_state(
        question.strip(),
        [item.id for item in scope_members],
        {item.id: item.name for item in scope_members},
        scope,
    )
    final: Answer | None = None
    emitted = False
    route_sent = False
    evidence_sent = False
    streamed = False
    first_token_ms: int | None = None

    def mark_first_token() -> None:
        nonlocal first_token_ms
        if first_token_ms is None:
            first_token_ms = int((time.perf_counter() - state["started"]) * 1000)

    def handles(citations: list[Citation]) -> dict:
        return {
            "handles": [
                {
                    "h": item.handle,
                    "kind": item.kind,
                    "document_id": item.document_id,
                    "page_no": item.page_no,
                    "bbox": item.bbox,
                    "title": item.title,
                    "snippet": item.snippet,
                    "member_name": item.member_name,
                    "unconfirmed": item.unconfirmed,
                }
                for item in citations
            ]
        }

    for mode, chunk in graph.stream(state, stream_mode=["updates", "custom"]):
        if mode == "custom":
            if not isinstance(chunk, dict):
                continue
            kind = chunk.get("type")
            text = str(chunk.get("text", ""))
            if not text:
                continue
            if kind == "token":
                mark_first_token()
                streamed = True
                yield "token", {"text": text}
            elif kind == "reset":
                mark_first_token()
                streamed = True
                yield "reset", {"text": text}
            continue
        for node, payload in chunk.items():
            if node == "retrieve":
                if not route_sent:
                    route_sent = True
                    yield "route", {"intent": "narrative", "member_scope": scope}
                if not evidence_sent:
                    evidence_sent = True
                    yield "evidence", handles(list(payload.get("preview", [])))
            if not isinstance(payload, dict):
                continue
            answer = payload.get("answer")
            if isinstance(answer, Answer) and not emitted:
                emitted = True
                final = answer
                if not route_sent:
                    route_sent = True
                    yield "route", {"intent": answer.intent, "member_scope": scope}
                if not evidence_sent:
                    evidence_sent = True
                    yield "evidence", handles(answer.citations)
                if not streamed:
                    mark_first_token()
                    for piece in _chunks(answer.answer):
                        yield "token", {"text": piece}
                for item in answer.citations:
                    yield "citation", {
                        "h": item.handle,
                        "document_id": item.document_id,
                        "page_no": item.page_no,
                        "bbox": item.bbox,
                    }
                if answer.note:
                    yield "warning", {"code": "note", "message": answer.note}
                yield "done", {
                    "intent": answer.intent,
                    "latency_ms": answer.latency_ms,
                    "degraded": answer.degraded,
                }
    if final is None:
        final = _no_answer("档案里没有找到相关资料。")
        final.member_scope = scope
        yield "route", {"intent": final.intent, "member_scope": scope}
        yield "token", {"text": final.answer}
        yield "done", {"intent": final.intent, "latency_ms": 0, "degraded": False}
    final.first_token_ms = first_token_ms or 0
    yield "result", final


def _chunks(text: str, size: int = 24):
    for index in range(0, len(text), size):
        yield text[index : index + size]
