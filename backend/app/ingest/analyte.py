"""指标行识别：从化验单文本里抽 名称 / 数值 / 单位 / 参考范围。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.store.models import Analyte

_UNIT_RE = re.compile(
    r"(10\^?1[269]\s*/\s*[Ll]|mmol\s*/\s*[Ll]|[μu]mol\s*/\s*[Ll]|g\s*/\s*[Ll]|"
    r"U\s*/\s*[Ll]|mIU\s*/\s*[Ll]|pmol\s*/\s*[Ll]|mg\s*/\s*[dD][Ll]|%|mmHg)",
)
_RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|–|—|~|～|至|--)\s*(\d+(?:\.\d+)?)")
_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")
# 只看真正的标记列：单独的 H/L 或箭头，中文用「偏高 / 增高 / 偏低 / 降低」。
# 不能直接匹配裸 "L"，否则 mmol/L 里的 L 会把正常值判成偏低。
_FLAG_HIGH_RE = re.compile(r"↑|(?:^|\s)H(?:\s|$)|偏高|增高|升高")
_FLAG_LOW_RE = re.compile(r"↓|(?:^|\s)L(?:\s|$)|偏低|降低")

_FULLWIDTH = str.maketrans(
    {
        "．": ".",
        "－": "-",
        "～": "~",
        "：": ":",
        "，": ",",
        "　": " ",
        "％": "%",
        **{chr(0xFF10 + i): str(i) for i in range(10)},
    }
)


@dataclass(frozen=True)
class AnalyteDict:
    entries: tuple[tuple[str, Analyte], ...]

    @classmethod
    def load(cls, db: Session) -> AnalyteDict:
        rows = db.scalars(select(Analyte)).all()
        pairs: list[tuple[str, Analyte]] = []
        for row in rows:
            for alias in [row.name_cn, *row.aliases]:
                alias = alias.strip()
                if len(alias) >= 2:
                    pairs.append((alias, row))
        # 长别名优先，避免「总胆固醇」被「胆固醇」截胡
        pairs.sort(key=lambda item: len(item[0]), reverse=True)
        return cls(entries=tuple(pairs))

    def match(self, text: str) -> tuple[str, Analyte] | None:
        for alias, row in self.entries:
            if alias in text:
                return alias, row
        return None

    def find_question_analytes(self, text: str) -> list[Analyte]:
        found: list[Analyte] = []
        seen: set[str] = set()
        for alias, row in self.entries:
            if alias in text and row.id not in seen:
                found.append(row)
                seen.add(row.id)
        return found


@dataclass
class ParsedLabRow:
    analyte_id: str | None
    analyte_name: str
    value_text: str
    value_num: float | None
    unit: str | None
    ref_low: float | None
    ref_high: float | None
    flag: str
    confidence: float
    source_text: str
    page_no: int
    bbox: list[float] | None


def _norm(text: str) -> str:
    # PDF 常把微符号 μ 抽成 U+00B5（micro sign）或 U+3395；统一成希腊字母 μ，
    # 否则单位正则匹配不到，unit 会丢。
    normalized = (
        text.translate(_FULLWIDTH)
        .replace("\u00b5", "μ")
        .replace("\u3395", "μ")
        .replace("\u00a0", " ")
        .strip()
    )
    # 千分位不是小数分隔符；先去掉数字之间的逗号，避免 1,234 被拆成 1 和 234。
    return re.sub(r"(?<=\d),(?=\d)", "", normalized)


def _flag(value: float | None, low: float | None, high: float | None, raw: str) -> str:
    # 产品红线：没有原文参考区间就不能判正常/偏高/偏低，即使原文带了 ↑/↓ 也只作为
    # 原文提示留在 source_text，不据此派生 flag（docs/04 第 6.1 节）。
    if low is None and high is None:
        return "unknown"
    if _FLAG_HIGH_RE.search(raw):
        return "high"
    if _FLAG_LOW_RE.search(raw):
        return "low"
    if value is None:
        return "unknown"
    if high is not None and value > high:
        return "high"
    if low is not None and value < low:
        return "low"
    return "normal"


def parse_line(
    line: str, dictionary: AnalyteDict, page_no: int, bbox: list[float] | None
) -> ParsedLabRow | None:
    raw = _norm(line)
    if len(raw) < 4 or len(raw) > 240:
        return None
    matched = dictionary.match(raw)
    if matched is None:
        return None
    alias, analyte = matched

    range_match = _RANGE_RE.search(raw)
    ref_low = ref_high = None
    value_span = range_match.span() if range_match else None
    if range_match:
        ref_low, ref_high = float(range_match.group(1)), float(range_match.group(2))

    # 从指标名之后取第一个数字，避免把名称里的数字（如 维生素B12、HbA1c）
    # 或参考区间里的数字当成结果值。指标名在结果之后的反常排版再退回全行。
    alias_start = raw.find(alias)
    search_from = alias_start + len(alias) if alias_start >= 0 else 0

    def _candidate(start_from: int):
        for hit in _NUM_RE.finditer(raw, start_from):
            if value_span and value_span[0] <= hit.start() < value_span[1]:
                continue
            return hit
        return None

    value_hit = _candidate(search_from) or _candidate(0)
    if value_hit is None:
        return None
    value = float(value_hit.group())
    value_text = value_hit.group()

    unit_match = _UNIT_RE.search(raw)
    unit = unit_match.group().replace(" ", "") if unit_match else None

    low = ref_low
    high = ref_high

    if ref_low is not None:
        confidence = 0.8
    elif unit is not None:
        confidence = 0.6
    else:
        confidence = 0.45

    return ParsedLabRow(
        analyte_id=analyte.id,
        analyte_name=analyte.name_cn,
        value_text=value_text,
        value_num=value,
        unit=unit,
        ref_low=low,
        ref_high=high,
        flag=_flag(value, low, high, raw),
        confidence=confidence,
        source_text=raw[:300],
        page_no=page_no,
        bbox=bbox,
    )


def extract_rows(
    pages: list[tuple[int, str, list[tuple[str, list[float]]]]],
    dictionary: AnalyteDict,
) -> list[ParsedLabRow]:
    """pages: [(page_no, page_text, [(block_text, bbox), ...])]. 一行只认一次。"""
    rows: list[ParsedLabRow] = []
    seen: set[tuple[int, str]] = set()
    for page_no, _page_text, blocks in pages:
        for block_text, bbox in blocks:
            for line in block_text.splitlines():
                row = parse_line(line, dictionary, page_no, bbox)
                if row is None:
                    continue
                key = (page_no, row.analyte_name + row.source_text[:20])
                if key in seen:
                    continue
                seen.add(key)
                rows.append(row)
    return rows


def measured_date(candidates: list[date | None]) -> date | None:
    for item in candidates:
        if item is not None:
            return item
    return None
