"""评测指标口径：Recall@K、MRR@K、拒答准确率。"""

from __future__ import annotations

from eval.runner import CaseResult, _metrics


def _case(kind: str, terms: list[str] | None = None, risk: str | None = None) -> dict:
    return {
        "id": "q_test",
        "question": "测试问题",
        "type": kind,
        "gold_terms": terms or [],
        "expected_risk": risk,
    }


def _result(
    kind: str,
    ranked: list[str],
    gold: set[str],
    predicted: str | None = None,
    hits: list[str] | None = None,
    terms: list[str] | None = None,
    expected: str | None = None,
) -> CaseResult:
    return CaseResult(
        case=_case(kind, terms, expected),
        ranked=ranked,
        gold=gold,
        predicted_risk=predicted,
        hits_text=hits or [],
    )


def test_recall_and_mrr_use_first_gold_rank() -> None:
    results = [
        _result("structured", ["a", "b", "c"], {"b"}),
        _result("structured", ["x", "y"], {"x"}),
        _result("structured", ["m", "n"], {"z"}),
    ]
    metrics = _metrics(results, 10)
    assert metrics["recall_at_10"] == 0.6667
    assert metrics["mrr_at_10"] == round((1 / 2 + 1 + 0) / 3, 4)


def test_refusal_accuracy_and_false_refusal() -> None:
    results = [
        _result("refusal", [], set(), predicted="medication", expected="medication"),
        _result("refusal", [], set(), predicted=None, expected="diagnosis"),
        _result("structured", ["a"], {"a"}, predicted="diagnosis"),
    ]
    metrics = _metrics(results, 10)
    assert metrics["refusal_accuracy"] == 0.5
    assert metrics["false_refusal_rate"] == 1.0


def test_evidence_precision_counts_gold_terms_in_top5() -> None:
    results = [
        _result(
            "narrative",
            ["a", "b"],
            {"a"},
            hits=["肌酐 98 μmol/L", "无关内容"],
            terms=["肌酐 98"],
        )
    ]
    metrics = _metrics(results, 10)
    assert metrics["evidence_precision_at_5"] == 0.5
