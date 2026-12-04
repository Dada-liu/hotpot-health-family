"""API 入参与出参。字段与校验规则是契约的一部分（docs/06）。"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.settings.schema import HouseholdConfig

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
Sex = Literal["male", "female", "other", "unknown"]
Role = Literal["owner", "member", "viewer"]


class BootstrapIn(BaseModel):
    household_name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=255)
    password: str = Field(min_length=10, max_length=128)
    timezone: str = Field(default="Asia/Shanghai", max_length=64)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        value = value.strip().lower()
        if not _EMAIL_RE.match(value):
            raise ValueError("邮箱格式不正确")
        return value


class LoginIn(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return value.strip().lower()


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    household_id: str
    email: str
    role: Role
    member_id: str | None


class AuthOut(BaseModel):
    user: UserOut
    csrf_token: str


class MemberIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    relation: str = Field(min_length=1, max_length=30)
    sex: Sex = "unknown"
    birth_date: date | None = None
    aliases: list[str] = Field(default_factory=list, max_length=10)
    is_minor: bool = False
    note: str | None = Field(default=None, max_length=500)

    @field_validator("birth_date")
    @classmethod
    def _not_future(cls, value: date | None) -> date | None:
        if value and value > date.today():
            raise ValueError("出生日期不能晚于今天")
        return value

    @field_validator("aliases")
    @classmethod
    def _alias_length(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if any(len(item) > 20 for item in cleaned):
            raise ValueError("称呼不超过 20 个字符")
        return cleaned

    @model_validator(mode="after")
    def _minor_needs_birth_date(self) -> MemberIn:
        if self.is_minor and self.birth_date is None:
            raise ValueError("未成年成员需要填写出生日期，以便确定监护关系")
        return self


class MemberPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    relation: str | None = Field(default=None, min_length=1, max_length=30)
    sex: Sex | None = None
    birth_date: date | None = None
    aliases: list[str] | None = Field(default=None, max_length=10)
    is_minor: bool | None = None
    note: str | None = Field(default=None, max_length=500)

    @field_validator("birth_date")
    @classmethod
    def _not_future(cls, value: date | None) -> date | None:
        if value and value > date.today():
            raise ValueError("出生日期不能晚于今天")
        return value

    @model_validator(mode="after")
    def _at_least_one(self) -> MemberPatch:
        if not self.model_fields_set:
            raise ValueError("至少提供一个要修改的字段")
        return self


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    relation: str
    sex: Sex
    birth_date: date | None
    aliases: list[str]
    is_minor: bool
    note: str | None
    created_at: datetime


# ---------- M1：文档与问答 ----------

DocType = Literal[
    "exam_report",
    "lab_report",
    "outpatient_note",
    "discharge_summary",
    "imaging_report",
    "prescription",
    "billing",
    "invoice",
    "vaccine",
    "other",
]
DocStatus = Literal[
    "uploaded",
    "classified",
    "parsed",
    "structured",
    "chunked",
    "indexed",
    "needs_review",
    "confirmed",
    "failed",
]


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    member_id: str
    doc_type: DocType
    org: str | None
    doc_date: date | None
    status: DocStatus
    review_status: str
    page_count: int | None
    file_size: int
    mime: str
    error_code: str | None
    created_at: datetime


class DocumentUploadOut(BaseModel):
    document_id: str
    status: DocStatus
    duplicate: bool
    document: DocumentOut
    job_id: str | None = None


class DocumentListOut(BaseModel):
    """文档库列表：筛选后的分页结果。"""

    items: list[DocumentOut]
    total: int
    page: int
    size: int


class LabResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    analyte_name: str
    value_text: str
    value_num: float | None
    unit: str | None
    ref_low: float | None
    ref_high: float | None
    flag: str
    measured_at: date | None
    confidence: float
    review_status: str
    page_no: int
    bbox: list[float] | None
    confirmed_by: str | None = None
    confirmed_at: datetime | None = None
    original_value: dict | None = None


class LabResultPatch(BaseModel):
    analyte_name: str | None = Field(default=None, min_length=1, max_length=80)
    value_text: str | None = Field(default=None, min_length=1, max_length=64)
    unit: str | None = Field(default=None, max_length=32)
    ref_low: float | None = None
    ref_high: float | None = None
    flag: Literal["normal", "high", "low", "unknown"] | None = None
    measured_at: date | None = None
    # 逐项处置：confirmed=接受（含修改后接受）、pending=恢复待确认、rejected=忽略
    review_status: Literal["pending", "confirmed", "rejected"] | None = None

    @model_validator(mode="after")
    def _at_least_one(self) -> LabResultPatch:
        if not self.model_fields_set:
            raise ValueError("至少提供一个要修改的字段")
        return self


class PageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    page_no: int
    width_pt: float
    height_pt: float


class DocumentDetailOut(BaseModel):
    document: DocumentOut
    pages: list[PageOut]
    results: list[LabResultOut]
    pending_count: int


class SeriesPointOut(BaseModel):
    measured_at: date
    value_num: float
    value_text: str
    flag: str
    document_id: str
    page_no: int | None = None


class SeriesOut(BaseModel):
    """一个指标在**同一单位**下的时间序列；跨单位不合并。"""

    analyte_id: str
    analyte_name: str
    unit: str | None
    ref_low: float | None
    ref_high: float | None
    member_id: str | None = None
    member_name: str | None = None
    points: list[SeriesPointOut]


class AskIn(BaseModel):
    member_id: str | None = Field(default=None, max_length=64)
    member_scope: Literal["self", "all"] = "self"
    question: str = Field(min_length=1, max_length=500)
    conversation_id: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def _single_member_needs_id(self) -> AskIn:
        if self.member_scope == "self" and not self.member_id:
            raise ValueError("按单个成员提问时必须提供 member_id")
        return self


class CitationOut(BaseModel):
    handle: str
    kind: Literal["chunk", "lab"]
    document_id: str
    page_no: int
    bbox: list[float] | None
    title: str
    snippet: str
    unconfirmed: bool = False
    member_name: str | None = None


class AskOut(BaseModel):
    intent: str
    answer: str
    citations: list[CitationOut]
    risk: str | None
    note: str | None
    degraded: bool
    latency_ms: int
    conversation_id: str | None = None
    context_note: str | None = None
    member_scope: Literal["self", "all"] = "self"
    series: list[SeriesOut] = Field(default_factory=list)


# ---------- M2：提醒 ----------

ReminderKind = Literal["medication", "followup", "exam", "vaccine", "custom"]
ReminderStatus = Literal["proposed", "active", "paused", "ended"]


class ReminderIn(BaseModel):
    member_id: str = Field(min_length=1, max_length=64)
    kind: ReminderKind = "custom"
    title: str = Field(min_length=1, max_length=120)
    detail: str | None = Field(default=None, max_length=1000)
    rrule: str = Field(min_length=5, max_length=300)
    dtstart: datetime
    timezone: str = Field(default="Asia/Shanghai", max_length=64)


class ReminderPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    detail: str | None = Field(default=None, max_length=1000)
    rrule: str | None = Field(default=None, min_length=5, max_length=300)
    dtstart: datetime | None = None
    status: Literal["active", "paused", "ended"] | None = None


class ReminderOut(BaseModel):
    id: str
    member_id: str
    kind: str
    title: str
    detail: str | None
    rrule: str
    dtstart: datetime
    timezone: str
    status: str
    source: str
    source_document_id: str | None
    next_due: list[datetime]
    created_at: datetime


class NotificationOut(BaseModel):
    occurrence_id: str
    reminder_id: str
    title: str
    kind: str
    member_id: str
    member_name: str
    due_at: datetime
    status: str
    read_at: datetime | None


class OccurrenceActionIn(BaseModel):
    action: Literal["done", "skip", "snooze"]
    minutes: int = Field(default=60, ge=10, le=1440)


class NotificationListOut(BaseModel):
    unread: int
    items: list[NotificationOut]


# ---------- M2：健康概览 ----------


class LatestValueOut(BaseModel):
    analyte_id: str | None
    analyte_name: str
    value_text: str
    value_num: float | None
    unit: str | None
    ref_low: float | None
    ref_high: float | None
    flag: str
    measured_at: date | None
    document_id: str
    page_no: int


class TimelineItemOut(BaseModel):
    document_id: str
    doc_type: str
    doc_date: date | None
    org: str | None
    status: str
    review_status: str


class MemberOverviewOut(BaseModel):
    member_id: str
    name: str
    latest: list[LatestValueOut]
    series: list[SeriesOut]
    timeline: list[TimelineItemOut]
    document_count: int
    pending_count: int


# ---------- M4：设置（契约见 docs/06 第 4.2.3 节） ----------


class SectionStatusOut(BaseModel):
    ok: bool
    latency_ms: int
    detail: str
    model: str | None = None
    dim: int | None = None


class ReindexOut(BaseModel):
    state: Literal["idle", "running", "done", "failed"]
    total: int
    done: int
    error: str | None = None


class SettingsOut(BaseModel):
    revision: int
    updated_at: datetime | None
    updated_by: str | None
    allow_external: bool
    config: HouseholdConfig
    defaults: HouseholdConfig  # env 默认值，供"恢复默认"使用
    sources: dict[str, str]
    health: dict[str, SectionStatusOut]
    embed_stale_chunks: int
    reindex: ReindexOut


class SettingsPutIn(BaseModel):
    revision: int = Field(ge=0)
    config: HouseholdConfig


class SettingsTestIn(BaseModel):
    sections: list[str] | None = None
    config: HouseholdConfig | None = None  # 不传则测当前生效配置


class SettingsTestOut(BaseModel):
    results: dict[str, SectionStatusOut]


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    kind: str
    status: str
    attempts: int
    max_attempts: int
    error_code: str | None
    document_id: str | None = None
    created_at: datetime
    updated_at: datetime
