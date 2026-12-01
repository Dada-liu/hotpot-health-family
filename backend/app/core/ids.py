"""ULID 生成。不引入额外依赖：48 位毫秒时间戳 + 80 位随机数，Crockford Base32。"""

from __future__ import annotations

import secrets
import time

_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _encode(value: int, length: int) -> str:
    chars = []
    for _ in range(length):
        chars.append(_ALPHABET[value & 31])
        value >>= 5
    return "".join(reversed(chars))


def ulid() -> str:
    timestamp = int(time.time() * 1000) & ((1 << 48) - 1)
    randomness = secrets.randbits(80)
    return _encode(timestamp, 10) + _encode(randomness, 16)


def new_id(prefix: str) -> str:
    """带类型前缀的 ID，例如 mem_01JC...。"""
    return f"{prefix}_{ulid()}"
