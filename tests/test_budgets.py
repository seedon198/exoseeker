"""Resource admission tests against disposable stores and local mock byte streams."""

import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from types import SimpleNamespace

import pytest

from exoseeker import budgets as b
from exoseeker.store import Store

CFG = b.Budget(85, 90, 1024, 4096, 30, 1024)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "store")


@pytest.fixture
def clock(monkeypatch):
    class Clock:
        now = 10**18

        def time_ns(self):
            return self.now

        def sleep(self, duration):
            assert 0 < duration <= 60
            self.now += round(duration * b.SECOND)

    fake = Clock()
    monkeypatch.setattr(b, "time", fake)
    return fake


class Response:
    headers = {}

    def __init__(self, *chunks):
        self.content = chunks

    def iter_content(self, size):
        self.requested = size
        yield from self.content


@pytest.mark.parametrize("key", b.LIMITS.keys())
def test_strict_budget_bounds(key):
    base = asdict(CFG)
    assert b.Budget.from_dict(base) == CFG
    low, high = b.LIMITS[key]
    for value in [True, float(low), low - 1, high + 1, None, "1"]:
        with pytest.raises(ValueError, match=key):
            b.Budget.from_dict(base | {key: value})
    with pytest.raises(ValueError):
        b.Budget.from_dict(base | {"unrecognized": 1})
    del base[key]
    with pytest.raises(ValueError):
        b.Budget.from_dict(base)


def test_pressure_is_immediate_and_local(tmp_path, store, monkeypatch):
    readings = SimpleNamespace(free=1100 * b.MIB, percent=50, cpu=5)
    monkeypatch.setattr(b.shutil, "disk_usage", lambda path: readings)
    monkeypatch.setattr(b.psutil, "virtual_memory", lambda: readings)

    def cpu(interval):
        assert interval is None
        return readings.cpu

    monkeypatch.setattr(b.psutil, "cpu_percent", cpu)
    assert b.pressure(store, CFG) == ""
    assert b.pressure(store, CFG, incoming_bytes=100 * b.MIB) == "disk reserve"
    readings.percent = 90
    assert b.pressure(store, CFG) == "memory pressure"
    readings.percent = 10
    readings.cpu = 85
    assert b.pressure(store, CFG) == "cpu pressure"
    readings.cpu = 10
    readings.free = 8 * 2**30
    assert b.pressure(store, CFG, incoming_bytes=4096 * b.MIB - 1) == "storage cap"
    sibling = tmp_path / "results"
    sibling.mkdir()
    with (sibling / "huge").open("wb") as f:
        f.truncate(5 * 2**30)
    assert b.pressure(store, CFG) == ""
    (store.root / "link").symlink_to(sibling)
    assert b.pressure(store, CFG) == "resource check failed"
    with pytest.raises(ValueError):
        b.pressure(store, CFG, incoming_bytes=-1)


def test_concurrent_requests_share_one_admission_and_reopen(store, clock):
    barrier = threading.Barrier(4)

    def caller(_):
        barrier.wait(timeout=10)
        return b.reserve_request(store, CFG)

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sorted(pool.map(caller, range(4))) == [0, 2, 2, 2]
    reopened = Store(store.root)
    assert b.reserve_request(reopened, CFG) == 2
    clock.sleep(0.5)
    assert b.reserve_request(reopened, CFG) == 1.5
    b.wait_request(reopened, CFG)
    assert b.reserve_request(store, CFG) == 2


def test_cancellation_and_invalid_state(store, clock):
    stop = threading.Event()
    stop.set()
    with pytest.raises(InterruptedError):
        b.wait_request(store, CFG, stop=stop)
    with pytest.raises(InterruptedError):
        list(b.chunks(store, CFG, Response(b"a"), max_bytes=1, stop=stop))
    assert b.reserve_request(store, CFG) == 0
    for value in ("malformed", "-1", str(clock.now + 61 * b.SECOND)):
        store.set("budget_request_ns", value)
        with pytest.raises(OSError):
            b.reserve_request(store, CFG)


def test_paced_across_failed_and_reopened_streams(store, clock):
    start = clock.now

    class Cancel:
        def wait(self, seconds):
            return seconds > 0

    with pytest.raises(InterruptedError):
        list(b.chunks(store, CFG, Response(b"a" * 256), max_bytes=256, stop=Cancel()))
    assert clock.now == start
    reply = Response(b"b" * 256, b"", b"c" * 128)
    assert list(b.chunks(Store(store.root), CFG, reply, max_bytes=384)) == [
        b"b" * 256,
        b"c" * 128,
    ]
    assert reply.requested == 256
    assert clock.now - start == 625_000_000
    assert int(store.setting("budget_bytes_ns")) == clock.now


def test_payload_limits_and_encoding(store, clock):
    for r in (Response(b"a" * 257), Response(b"a" * 256, b"b" * 2), Response("bad")):
        with pytest.raises(ValueError, match="chunk"):
            list(b.chunks(store, CFG, r, max_bytes=257))
    large = b.Budget.from_dict(asdict(CFG) | {"bytes_per_second": 2**20})
    bounded = Response(b"abc")
    assert list(b.chunks(store, large, bounded, max_bytes=3)) == [b"abc"]
    assert bounded.requested == 65536
    bounded.headers = {"Content-Encoding": "gzip"}
    with pytest.raises(ValueError, match="compressed"):
        list(b.chunks(store, large, bounded, max_bytes=3))


def test_tiny_frames_are_paced_in_bounded_blocks(store, clock):
    start = clock.now
    reply = Response(*(b"x" for _ in range(514)))
    blocks = list(b.chunks(store, CFG, reply, max_bytes=514))
    assert list(map(len, blocks)) == [256, 256, 2]
    assert b"".join(blocks) == b"x" * 514
    assert clock.now - start == 501_953_125


def test_stalled_tiny_frames_fail_closed(store, clock, monkeypatch):
    ticks = iter([0, 1, 42])
    monkeypatch.setattr(b, "monotonic", lambda: next(ticks))
    with pytest.raises(TimeoutError, match="block transfer"):
        list(b.chunks(store, CFG, Response(b"a", b"b"), max_bytes=2))
