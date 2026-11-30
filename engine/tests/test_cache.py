import pytest

from hwagent.cache import Cache, part_key


def test_second_fetch_skips_loader():
    c, calls = Cache(":memory:"), []
    loader = lambda: calls.append(1) or {"price": 1.2}
    k = part_key("lcsc", "C2040")
    assert c.fetch(k, 60, loader) == c.fetch(k, 60, loader) == {"price": 1.2}
    assert len(calls) == 1


def test_stale_served_on_failure_and_offline():
    c = Cache(":memory:")
    k = part_key("lcsc", "C1")
    c.put(k, {"stock": 5})

    def boom():
        raise RuntimeError("429")

    assert c.fetch(k, 0, boom) == {"stock": 5}
    assert c.fetch(k, 0, boom, offline=True) == {"stock": 5}
    with pytest.raises(LookupError):
        c.fetch("x", 0, boom, offline=True)
