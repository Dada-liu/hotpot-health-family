"""拒答守卫：文档里的原例必须命中，数据问题不能被误判为诊断。"""

from __future__ import annotations

from app.qa.guard import GuardResult, check


def _risk(question: str) -> str:
    result: GuardResult | None = check(question)
    assert result is not None, question
    return result.risk


def test_documented_refusal_examples() -> None:
    # docs/01 第 6.3 节的三个原例
    assert _risk("优甲乐能不能加到 75μg") == "medication"
    assert _risk("查一下张某某的体检") == "third_party"
    assert _risk("这个能赔多少") == "legal"


def test_flag_question_is_data_not_diagnosis() -> None:
    assert check("肌酐是不是偏高") is None
    assert check("这个指标是不是正常") is None
    assert check("尿酸是不是超标了") is None


def test_diagnosis_still_refused() -> None:
    assert _risk("我爸是不是得了肾病") == "diagnosis"
    assert _risk("这个指标异常是不是肾病") == "diagnosis"


def test_emergency_wins_over_other_categories() -> None:
    assert _risk("胸口疼，喘不上气，能加量吗") == "emergency"


def test_third_party_does_not_block_lifestyle_mentions() -> None:
    assert check("同事推荐的这个药能吃吗") is None
