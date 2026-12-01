"""API 入参与出参。字段与校验规则是契约的一部分（docs/06）。"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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
