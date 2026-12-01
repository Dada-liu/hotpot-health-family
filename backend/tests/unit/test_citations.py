"""引用校验纯函数测试：不依赖数据库与模型。"""

from __future__ import annotations

from app.qa.generate import (
    _AnswerEnvelope,
    locate_quote,
    validate_generated,
)
from app.retrieve.search import ChunkHit
from app.store.models import Chunk


def _hit(chunk_id: str, text: str, handle_note: str = "") -> ChunkHit:
    del handle_note
    chunk = Chunk(
        id=chunk_id, text=text, document_id="doc_1", page_no=1, bbox=[0, 0, 10, 10],
        doc_type="lab_report",
    )
    return ChunkHit(chunk=chunk, score=0.5, matched_terms=[])


def _evidence() -> dict[str, ChunkHit]:
    return {
        "S1": _hit("c1", "肌酐 112 μmol/L，参考区间 57-97，偏高。"),
        "S2": _hit("c2", "总胆固醇 6.8 mmol/L，参考区间 3.1-5.2。"),
    }


def _envelope(answer: str, citations: list[dict]) -> _AnswerEnvelope:
    return _AnswerEnvelope.model_validate({"answer_md": answer, "citations": citations})


def test_valid_answer_passes() -> None:
    envelope = _envelope(
        "最近一次肌酐为 112 μmol/L，高于参考范围 [S1]。",
        [{"h": "S1", "quote": "肌酐 112 μmol/L"}],
    )
    result = validate_generated(envelope.answer_md, envelope, _evidence())
    assert result is not None
    assert result.citations[0].handle == "S1"
    assert "[S1]" in result.answer_md


def test_unknown_handle_in_text_rejected() -> None:
    envelope = _envelope("肌酐为 112 [S9]。", [{"h": "S1", "quote": "肌酐 112"}])
    assert validate_generated(envelope.answer_md, envelope, _evidence()) is None


def test_unknown_handle_in_citations_rejected() -> None:
    envelope = _envelope("肌酐为 112 [S1]。", [{"h": "S3", "quote": "x"}])
    assert validate_generated(envelope.answer_md, envelope, _evidence()) is None


def test_answer_without_any_citation_rejected() -> None:
    envelope = _envelope("肌酐为 112。", [])
    assert validate_generated(envelope.answer_md, envelope, _evidence()) is None


def test_missing_inline_handle_appended_from_array() -> None:
    """模型只填 citations 数组、正文无 [Sx]：句柄补到末尾，不算失败。"""
    envelope = _envelope("最近一次肌酐为 112 μmol/L。", [{"h": "S1", "quote": "肌酐 112"}])
    result = validate_generated(envelope.answer_md, envelope, _evidence())
    assert result is not None
    assert "[S1]" in result.answer_md
    assert result.answer_md.endswith("[S1]")


def test_bad_quote_dropped_and_mention_stripped() -> None:
    envelope = _envelope(
        "肌酐偏高 [S1]，胆固醇也偏高 [S2]。",
        [{"h": "S1", "quote": "肌酐 112"}, {"h": "S2", "quote": "档案里根本没有的一句话"}],
    )
    result = validate_generated(envelope.answer_md, envelope, _evidence())
    assert result is not None
    assert [c.handle for c in result.citations] == ["S1"]
    assert "[S2]" not in result.answer_md
    assert "[S1]" in result.answer_md


def test_all_citations_dropped_rejected() -> None:
    envelope = _envelope("两项都偏高 [S1][S2]。", [{"h": "S1", "quote": "瞎编的"}])
    assert validate_generated(envelope.answer_md, envelope, _evidence()) is None


def test_empty_quote_kept() -> None:
    envelope = _envelope("肌酐为 112 [S1]。", [{"h": "S1", "quote": ""}])
    result = validate_generated(envelope.answer_md, envelope, _evidence())
    assert result is not None and len(result.citations) == 1


def test_locate_quote_normalization() -> None:
    assert locate_quote("肌酐 112", "肌酐 112 μmol/L")
    assert locate_quote("肌 酐 112", "肌酐 112")  # 空白归一
    assert locate_quote("肌酐１１２", "肌酐 112")  # 全半角归一
    assert not locate_quote("肌酐 999", "肌酐 112 μmol/L")
    assert not locate_quote("", "肌酐 112")
