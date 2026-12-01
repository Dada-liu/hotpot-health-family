from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.api.schemas import MemberIn, MemberPatch


def test_minor_requires_birth_date() -> None:
    with pytest.raises(ValidationError):
        MemberIn(name="张一诺", relation="女儿", is_minor=True)


def test_birth_date_cannot_be_future() -> None:
    with pytest.raises(ValidationError):
        MemberIn(
            name="张一诺",
            relation="女儿",
            birth_date=date.today() + timedelta(days=1),
        )


def test_aliases_are_trimmed() -> None:
    member = MemberIn(name="张建国", relation="父亲", aliases=[" 我爸 ", ""])
    assert member.aliases == ["我爸"]


def test_patch_requires_a_field() -> None:
    with pytest.raises(ValidationError):
        MemberPatch()


def test_patch_accepts_single_field() -> None:
    patch = MemberPatch(note="高血压史")
    assert patch.model_dump(exclude_unset=True) == {"note": "高血压史"}
