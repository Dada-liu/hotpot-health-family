"""指标抽取与文档日期的回归测试：覆盖审计发现的错值/错日期场景。"""

from __future__ import annotations

from datetime import date

from app.ingest.analyte import AnalyteDict, _flag, parse_line
from app.ingest.pdf import find_date
from app.store.models import Analyte


def _dict(*analytes: Analyte) -> AnalyteDict:
    return AnalyteDict(entries=tuple((item.name_cn, item) for item in analytes))


def _analyte(code: str, name: str, low: float | None, high: float | None) -> Analyte:
    return Analyte(
        id=f"ana_{code}",
        code=code,
        name_cn=name,
        aliases=[name],
        default_unit=None,
        ref_low=low,
        ref_high=high,
        category="test",
    )


def test_missing_reference_is_unknown() -> None:
    assert _flag(5.0, None, None, "肌酐 5") == "unknown"
    assert _flag(None, None, None, "肌酐") == "unknown"
    assert _flag(5.0, 3.0, 7.0, "肌酐 5") == "normal"


def test_missing_reference_does_not_fall_back_to_dictionary() -> None:
    """产品红线：原文没印参考区间，不能用词典默认值回填并判偏高/正常。"""
    item = _analyte("cr", "肌酐", 57.0, 97.0)
    row = parse_line("肌酐 112 μmol/L", _dict(item), 1, None)
    assert row is not None
    assert row.value_num == 112.0
    assert row.ref_low is None
    assert row.ref_high is None
    assert row.flag == "unknown"
    assert row.unit == "μmol/L"


def test_source_arrow_without_range_is_still_unknown() -> None:
    item = _analyte("cr", "肌酐", 57.0, 97.0)
    row = parse_line("肌酐 112 μmol/L ↑", _dict(item), 1, None)
    assert row is not None
    assert row.flag == "unknown"
    assert row.ref_low is None


def test_missing_unit_is_not_invented() -> None:
    item = _analyte("cr", "肌酐", 57.0, 97.0)
    row = parse_line("肌酐 112 57-97", _dict(item), 1, None)
    assert row is not None
    assert row.unit is None
    assert row.flag == "high"


def test_micro_sign_unit_is_normalized() -> None:
    item = _analyte("cr", "肌酐", 57.0, 97.0)
    row = parse_line("肌酐 112 \u00b5mol/L 57-97", _dict(item), 1, None)
    assert row is not None
    assert row.unit == "μmol/L"


def test_value_after_analyte_name_ignores_digits_in_name() -> None:
    item = _analyte("b12", "维生素B12", 200.0, 900.0)
    row = parse_line("维生素B12 500 200-900 pg/mL", _dict(item), 1, None)
    assert row is not None
    assert row.value_num == 500.0
    assert row.flag == "normal"


def test_thousands_separator_is_not_split() -> None:
    item = _analyte("cr", "肌酐", 57.0, 97.0)
    row = parse_line("肌酐 1,234 57-97 μmol/L", _dict(item), 1, None)
    assert row is not None
    assert row.value_num == 1234.0
    assert row.flag == "high"


def test_document_date_prefers_report_and_skips_birth_date() -> None:
    text = "姓名：王小悦 出生日期：2015-03-21 报告日期：2026-03-15"
    assert find_date(text) == date(2026, 3, 15)
    assert find_date("姓名：王小悦 出生日期：2015-03-21") is None
    assert find_date("采样日期：2026-03-14 报告日期：2026-03-15") == date(2026, 3, 15)
    assert find_date("打印日期：2026-03-16") == date(2026, 3, 16)
    assert find_date("报告日期：2026-03") is None
