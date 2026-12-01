from app.core.security import (
    csrf_tokens_match,
    hash_password,
    password_problem,
    verify_password,
)


def test_password_roundtrip() -> None:
    digest = hash_password("family2026ok")
    assert digest.startswith("$argon2id$")
    assert verify_password(digest, "family2026ok")
    assert not verify_password(digest, "family2026KO")


def test_verify_rejects_garbage_hash() -> None:
    assert not verify_password("not-a-hash", "whatever")


def test_csrf_match() -> None:
    assert csrf_tokens_match("abc", "abc")
    assert not csrf_tokens_match("abc", "abd")
    assert not csrf_tokens_match(None, "abc")
    assert not csrf_tokens_match("abc", None)


def test_password_rules() -> None:
    assert password_problem("short1") is not None
    assert password_problem("1234567890") is not None
    assert password_problem("abcdefghij") is not None
    assert password_problem("family2026ok") is None
