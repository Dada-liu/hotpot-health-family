"""口令与会话令牌。M0：argon2id + Cookie 会话 + 双提交 CSRF。"""

from __future__ import annotations

import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)

CSRF_COOKIE = "fhk_csrf"
CSRF_HEADER = "X-CSRF-Token"
SESSION_COOKIE = "fhk_session"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def csrf_tokens_match(cookie_value: str | None, header_value: str | None) -> bool:
    if not cookie_value or not header_value:
        return False
    return secrets.compare_digest(cookie_value, header_value)


def password_problem(password: str) -> str | None:
    """返回错误说明，None 表示通过。规则见 docs/09 第 4.2 节。"""
    if len(password) < 10:
        return "口令至少 10 个字符"
    if password.isdigit() or password.isalpha():
        return "口令需要字母与数字混合"
    return None
