"""流式 JSON 解码与句柄增量校验的单元测试（不依赖数据库与模型）。"""

from __future__ import annotations

import json

from app.qa.stream import AnswerStreamDecoder


def _feed_one_by_one(decoder: AnswerStreamDecoder, text: str) -> str:
    out = []
    for char in text:
        out.append(decoder.feed(char))
    out.append(decoder.flush())
    return "".join(out)


def test_decodes_answer_md_across_chunk_boundaries() -> None:
    """逐字符喂入也要解出完整正文，且不把 JSON 结构漏给前端。"""
    body = json.dumps(
        {"answer_md": "肌酐 112 μmol/L [S1]。", "citations": [{"h": "S1", "quote": "肌酐 112"}]},
        ensure_ascii=False,
    )
    decoder = AnswerStreamDecoder({"S1"})
    streamed = _feed_one_by_one(decoder, body)
    assert streamed == "肌酐 112 μmol/L [S1]。"
    assert decoder.text == streamed
    assert decoder.violation is None


def test_unknown_handle_marks_violation() -> None:
    """正文只有 S1、S2 两条证据时，[S3] 属于越界引用，必须立刻爆 violation。"""
    decoder = AnswerStreamDecoder({"S1", "S2"})
    first = decoder.feed('{"answer_md": "参考范围 57-97 [S1]，')
    assert "57-97" in first
    assert decoder.violation is None
    decoder.feed("复查建议 [S3]。")
    assert decoder.violation == "S3"


def test_partial_handle_is_held_back() -> None:
    """半个句柄不能提前下发，否则前端会闪一下 "[S"。"""
    decoder = AnswerStreamDecoder({"S1"})
    out = decoder.feed('{"answer_md": "参考 57-97 [S')
    assert out == "参考 57-97 "
    out = decoder.feed("1]")
    assert out == "[S1]"
    assert decoder.text == "参考 57-97 [S1]"


def test_escape_sequences_are_decoded() -> None:
    """\\n、\\u4e2d 这类转义要解成真实字符，不能原样抛给前端。"""
    body = '{"answer_md": "第一行\\n第二行 \\u4e2d", "citations": []}'
    decoder = AnswerStreamDecoder(set())
    streamed = _feed_one_by_one(decoder, body)
    assert streamed == "第一行\n第二行 中"


def test_citations_before_answer_md_is_skipped() -> None:
    """模型把 citations 排在前面时仍要能定位到 answer_md。"""
    body = json.dumps(
        {"citations": [{"h": "S1", "quote": "q"}], "answer_md": "结论 [S1]。"},
        ensure_ascii=False,
    )
    decoder = AnswerStreamDecoder({"S1"})
    streamed = decoder.feed(body)
    assert streamed == "结论 [S1]。"
    assert decoder.violation is None


def test_non_string_answer_md_stops_streaming() -> None:
    """answer_md 不是字符串时不再流式，交给最终整体校验处理。"""
    decoder = AnswerStreamDecoder({"S1"})
    assert decoder.feed('{"answer_md": 42, "citations": []}') == ""
    assert decoder.text == ""
