"""Local admission limits and shared archive pacing for a single Store."""

import math
import os
import shutil
import stat
import time
from dataclasses import dataclass
from time import monotonic

import psutil

MIB = 2**20
SECOND = 10**9
LIMITS = {
    "cpu_percent": (1, 100),
    "memory_percent": (1, 100),
    "reserve_mb": (100, 2**20),
    "storage_mb": (1, 2**20),
    "requests_per_minute": (1, 60),
    "bytes_per_second": (1024, 2**30),
}


@dataclass(frozen=True, slots=True)
class Budget:
    cpu_percent: int
    memory_percent: int
    reserve_mb: int
    storage_mb: int
    requests_per_minute: int
    bytes_per_second: int

    def __post_init__(self):
        for name, (low, high) in LIMITS.items():
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{name} must be an integer in [{low}, {high}]")

    @classmethod
    def from_dict(cls, config):
        if not isinstance(config, dict) or config.keys() != LIMITS.keys():
            raise ValueError(
                "Supply exactly these resource limits: " + ", ".join(LIMITS)
            )
        return cls(**config)


def storage_bytes(root, *, stop_at=None):
    """Conservative volume estimate. Recheck at admission, never scan siblings."""
    total = 0
    pending = [root]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                meta = entry.stat(follow_symlinks=False)
                if stat.S_ISDIR(meta.st_mode):
                    pending.append(entry.path)
                elif not stat.S_ISREG(meta.st_mode):
                    raise OSError("Unexpected link or special file in store")
                total += max(meta.st_size, getattr(meta, "st_blocks", 0) * 512)
                if stop_at is not None and total >= stop_at:
                    return total
    return total


def pressure(store, budget, *, incoming_bytes=0):
    """Return an immediate deferral reason or an empty string. No polling loop."""
    if type(incoming_bytes) is not int or incoming_bytes < 0:
        raise ValueError("Invalid incoming byte count")
    try:
        if (
            shutil.disk_usage(store.root).free
            < budget.reserve_mb * MIB + incoming_bytes
        ):
            return "disk reserve"
        memory = psutil.virtual_memory().percent
        if not math.isfinite(memory) or memory >= budget.memory_percent:
            return "memory pressure"
        cpu = psutil.cpu_percent(interval=None)
        if not math.isfinite(cpu) or cpu >= budget.cpu_percent:
            return "cpu pressure"
        available = budget.storage_mb * MIB - incoming_bytes
        if available <= 0 or storage_bytes(store.root, stop_at=available) >= available:
            return "storage cap"
    except (OSError, psutil.Error):
        return "resource check failed"
    return ""


def _reserve(store, key, duration_ns):
    """Atomically take an available slot, without queueing or sleeping in SQLite."""
    with store.db(True) as db:
        now = time.time_ns()
        row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if row:
            value = row[0]
            if (
                not isinstance(value, str)
                or not value.isascii()
                or not value.isdecimal()
                or len(value) > 20
            ):
                raise OSError("Invalid rate accounting")
            wait = int(value) - now
            if wait > 60 * SECOND:
                raise OSError("Check UTC clock and rate accounting")
            if wait > 0:
                return wait / SECOND
        db.execute(
            "INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)",
            (key, str(now + duration_ns)),
        )
    return 0.0


def reserve_request(store, budget):
    """Return 0 for one debited HTTP request, otherwise seconds to retry admission."""
    n = budget.requests_per_minute
    return _reserve(store, "budget_request_ns", (60 * SECOND + n - 1) // n)


def _wait(stop, seconds=0):
    if stop is None:
        if seconds:
            time.sleep(seconds)
    elif stop.wait(seconds):
        raise InterruptedError("Transfer stopped")


def wait_request(store, budget, *, stop=None):
    """Interruptible admission for one HTTP request, including redirects."""
    _wait(stop)
    while delay := reserve_request(store, budget):
        _wait(stop, delay)


def _blocks(reply, size, remaining, stop):
    # An arbitrarily short HTTP frame must not force a SQLite transaction.
    pending = bytearray()
    _wait(stop)
    start = monotonic()
    for data in reply.iter_content(size):
        _wait(stop)
        if monotonic() - start > 40:
            raise TimeoutError("Archive block transfer exceeded 40 seconds")
        if not isinstance(data, bytes) or len(data) > min(size, remaining):
            raise ValueError("Invalid or oversized response chunk")
        remaining -= len(data)
        pending.extend(data)
        if len(pending) >= size:
            yield bytes(pending[:size])
            del pending[:size]
            _wait(stop)
            start = monotonic()
    if pending:
        yield bytes(pending)


def chunks(store, budget, reply, *, max_bytes, stop=None):
    """Pace bounded identity-encoded payloads across callers sharing this store."""
    if type(max_bytes) is not int or max_bytes < 0:
        raise ValueError("Invalid payload allowance")
    encoding = reply.headers.get("Content-Encoding", "identity")
    if encoding.lower().strip() != "identity":
        raise ValueError("Unexpected compressed payload")
    rate = budget.bytes_per_second
    size = min(65536, rate // 4)
    for data in _blocks(reply, size, max_bytes, stop):
        duration = (len(data) * SECOND + rate - 1) // rate
        while delay := _reserve(store, "budget_bytes_ns", duration):
            _wait(stop, delay)
        # Charge the first and the last chunk too. Cancellation forfeits the slot.
        _wait(stop, duration / SECOND)
        yield data
