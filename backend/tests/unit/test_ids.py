from app.core.ids import new_id, ulid


def test_ulid_shape() -> None:
    value = ulid()
    assert len(value) == 26
    assert all(c in "0123456789ABCDEFGHJKMNPQRSTVWXYZ" for c in value)


def test_ulid_monotonic_prefix() -> None:
    a = ulid()
    b = ulid()
    assert a[:10] <= b[:10]


def test_prefixed_ids_unique() -> None:
    ids = {new_id("mem") for _ in range(500)}
    assert len(ids) == 500
    assert all(i.startswith("mem_") and len(i) == 30 for i in ids)
