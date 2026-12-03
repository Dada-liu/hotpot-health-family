"""PDF 文本层解析与文档分类（不接 OCR）。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

import pymupdf


@dataclass
class ParsedBlock:
    page_no: int
    text: str
    bbox: list[float]
    reading_order: int
    block_type: str = "paragraph"
    conf: float = 0.99


@dataclass
class ParsedPage:
    page_no: int
    width_pt: float
    height_pt: float
    text: str
    blocks: list[ParsedBlock] = field(default_factory=list)


@dataclass
class ParsedDocument:
    pages: list[ParsedPage]
    page_count: int

    @property
    def text(self) -> str:
        return "\n".join(page.text for page in self.pages)

    @property
    def char_count(self) -> int:
        return sum(len(page.text.strip()) for page in self.pages)


def cjk_ratio(text: str) -> float:
    if not text:
        return 0.0
    cjk = sum(1 for char in text if "\u4e00" <= char <= "\u9fff")
    return cjk / len(text)


# docs/04 第 5.1 节文本层判定（页级）：字符足够且 CJK 占比够才走 text 路由
THIN_CHAR_MIN = 80
THIN_CJK_MIN = 0.15


def is_thin(text: str, min_chars: int = THIN_CHAR_MIN) -> bool:
    """页面文本层过薄（扫描件/拍照/纯图）时需要 OCR。"""
    return len(text.strip()) < min_chars or cjk_ratio(text) < THIN_CJK_MIN


def render_pages(
    data: bytes, page_nos: list[int], dpi: int = 200
) -> dict[int, tuple[bytes, int, int]]:
    """把指定页渲染成 PNG。返回 {page_no: (png_bytes, width_px, height_px)}。"""
    doc = pymupdf.open(stream=data, filetype="pdf")
    rendered: dict[int, tuple[bytes, int, int]] = {}
    try:
        for page_no in page_nos:
            if page_no < 1 or page_no > doc.page_count:
                continue
            pixmap = doc[page_no - 1].get_pixmap(dpi=dpi)
            rendered[page_no] = (pixmap.tobytes("png"), pixmap.width, pixmap.height)
    finally:
        doc.close()
    return rendered


def parse_pdf(data: bytes) -> ParsedDocument:
    doc = pymupdf.open(stream=data, filetype="pdf")
    pages: list[ParsedPage] = []
    try:
        for index in range(1, doc.page_count + 1):
            page = doc[index - 1]
            raw_blocks = page.get_text("blocks") or []
            blocks: list[ParsedBlock] = []
            order = 0
            for item in raw_blocks:
                x0, y0, x1, y1, text, _no, block_type = item[:7]
                text = (text or "").strip()
                if not text:
                    continue
                blocks.append(
                    ParsedBlock(
                        page_no=index,
                        text=text,
                        bbox=[float(x0), float(y0), float(x1), float(y1)],
                        reading_order=order,
                        block_type="figure" if block_type == 1 else "paragraph",
                    )
                )
                order += 1
            page_text = "\n".join(block.text for block in blocks)
            rect = page.rect
            pages.append(
                ParsedPage(
                    page_no=index,
                    width_pt=float(rect.width),
                    height_pt=float(rect.height),
                    text=page_text,
                    blocks=blocks,
                )
            )
    finally:
        doc.close()
    return ParsedDocument(pages=pages, page_count=len(pages))


DOC_TYPE_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("vaccine", ("疫苗", "接种证")),
    ("discharge_summary", ("出院小结", "出院记录", "出院诊断")),
    ("imaging_report", ("影像", "CT报告", "磁共振", "超声报告", "X线", "MRI")),
    ("prescription", ("处方", "用药医嘱")),
    ("invoice", ("发票", "增值税")),
    ("billing", ("费用清单", "收费明细", "住院费用")),
    ("outpatient_note", ("门诊病历", "门诊记录", "主诉", "现病史")),
    ("lab_report", ("检验报告", "化验单", "生化", "血常规", "尿常规", "检验科")),
    ("exam_report", ("体检报告", "健康体检", "体检结论", "总检")),
]

ORG_RE = re.compile(r"([\u4e00-\u9fa5]{2,20}(?:医院|体检中心|卫生院|门诊部|医学检验所|检测中心))")
DATE_RE = re.compile(r"(20\d{2})\s*[-年/.]\s*(\d{1,2})\s*[-月/.]\s*(\d{1,2})")
MONTH_RE = re.compile(r"(20\d{2})\s*[-年/.]\s*(\d{1,2})\s*月?")

# 报告日期优先，其次采样日期，最后打印日期；出生日期绝不能当文档日期。
_REPORT_DATE_LABELS = (
    "报告日期",
    "报告时间",
    "检查日期",
    "检查时间",
    "检验日期",
    "检验时间",
    "检测日期",
    "检测时间",
)
_SAMPLE_DATE_LABELS = ("采样日期", "采样时间", "送检日期", "采集日期", "标本日期")
_PRINT_DATE_LABELS = ("打印日期", "打印时间")
_BIRTH_MARKERS = ("出生日期", "出生年月", "生日")


def classify(text: str) -> tuple[str, float]:
    head = text[:2000]
    for doc_type, keywords in DOC_TYPE_RULES:
        hits = sum(1 for keyword in keywords if keyword in head)
        if hits:
            return doc_type, min(0.6 + 0.1 * hits, 0.95)
    return "other", 0.4


def find_org(text: str) -> str | None:
    match = ORG_RE.search(text[:3000])
    return match.group(1) if match else None


def _date_from_match(match: re.Match[str]) -> date | None:
    year, month, day = (int(part) for part in match.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _date_after(text: str, pos: int, window: int = 24) -> date | None:
    match = DATE_RE.search(text, pos)
    if match is None or match.start() - pos > window:
        return None
    return _date_from_match(match)


def _labeled_date(text: str, labels: tuple[str, ...]) -> date | None:
    for label in labels:
        for marker in re.finditer(label, text):
            found = _date_after(text, marker.end())
            if found is not None:
                return found
    return None


def find_date(text: str) -> date | None:
    head = text[:3000]
    for labels in (_REPORT_DATE_LABELS, _SAMPLE_DATE_LABELS, _PRINT_DATE_LABELS):
        found = _labeled_date(head, labels)
        if found is not None:
            return found

    # 没有字段标签时，退回到第一个完整日期，但跳过出生日期附近的日期。
    for match in DATE_RE.finditer(head):
        prefix = head[max(0, match.start() - 16) : match.start()]
        if any(marker in prefix for marker in _BIRTH_MARKERS):
            continue
        found = _date_from_match(match)
        if found is not None:
            return found
    return None
