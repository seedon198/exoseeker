"""Offline common-budget development trials. One process, one serial paired search."""

import argparse
import fcntl
import hashlib
import json
import math
import os
import re
import shutil
import signal
import time
from collections import Counter
from pathlib import Path
from threading import Event

if __name__ == "__main__":
    for name in (
        "VECLIB_MAXIMUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
    ):
        os.environ[name] = "1"

import psutil
from scipy.stats import binomtest

from experiments import paired_trials as pt

DESIGN = Path(__file__).with_name("design.json")
D = json.loads(DESIGN.read_bytes())
ID = dict(schema=D["schema"], label=D["label"])
ARMS = pt.ARMS
CAL = len(D["hosts"]) * D["per_host_calibration"]
EVAL = CAL + len(D["hosts"]) * D["per_host_evaluation"]
TOTAL = D["max_pairs"]
MIB = 2**20
LIMITS = [
    "Synthetic injections and transformed residuals of two previously examined development hosts.",
    "A common target for random sign triggers does not ensure equal realized trigger rates.",
    "No survey false-positive estimate or planet classification. Other hosts require independent testing.",
]


class BudgetError(RuntimeError):
    """Temporary resource guard. No new case should start."""


def plan():
    for split, stage in enumerate(("calibration", "evaluation")):
        for i in range(D["per_host_" + stage]):
            for tic in D["hosts"]:
                yield dict(
                    stage=stage,
                    kind="sign",
                    tic=tic,
                    draw=i,
                    seed=[D["seed"], tic, split, i],
                )
    i = 0
    for draw in range(D["per_host_per_cell_injections"]):
        for period in pt.CFG["period_bins_d"]:
            for ratio in pt.CFG["radius_ratios"]:
                for tic in D["hosts"]:
                    yield dict(
                        stage="injection",
                        kind="injection",
                        tic=tic,
                        draw=draw,
                        period=period,
                        radius_ratio=ratio,
                        seed=[D["seed"], tic, 2, i],
                    )
                i += 1


def identity(inputs):
    """Only the application's distribution version may differ without changing the recipe."""
    if (
        pt.ir.digest(DESIGN)
        != "c41b80bfbf23c1e6585e85972f96bc4bdf3ffb23f438216f01173bd38ad93623"
        or pt.ir.digest(pt.PLAN) != D["parent_design"]
        or D["hosts"] != pt.CFG["hosts"]
    ):
        raise ValueError("Different trial protocol")
    settings = pt.recipe(inputs)
    lock = (pt.ROOT / "uv.lock").read_bytes()
    neutral, n = re.subn(
        rb'(?m)^name = "exoseeker"\nversion = "[^"\n]+"$',
        b'name = "exoseeker"\nversion = "project"',
        lock,
    )
    if n != 1:
        raise ValueError("Unknown project lock")
    runtime = dict(lock_sha256=settings["sources"].pop("uv.lock"))
    settings["sources"]["dependencies_sha256"] = hashlib.sha256(neutral).hexdigest()
    settings["sources"]["calibration/run.py"] = pt.ir.digest(Path(__file__))
    settings["sources"]["calibration/design.json"] = pt.ir.digest(DESIGN)
    return settings | ID | dict(design=D, limitations=LIMITS), runtime


def signed(body):
    return body | dict(sha256=pt.digest(body))


def checked(path, pin=None, cap=128 * 1024):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > cap:
        raise ValueError("Missing or oversized calibration record")
    raw = path.read_bytes()
    obj = json.loads(raw)
    if (
        not isinstance(obj, dict)
        or any(obj.get(k) != v for k, v in ID.items())
        or raw != pt.pack(obj)
    ):
        raise ValueError("Unexpected calibration record")
    if pin is None:
        if obj.get("sha256") != pt.digest(
            {k: v for k, v in obj.items() if k != "sha256"}
        ):
            raise ValueError("Calibration metadata checksum failed")
    elif hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError("Calibration data checksum failed")
    return obj


def publish(path, body, replace=False, pin=None, cap=128 * 1024):
    if path.is_symlink() or len(pt.pack(body)) > cap:
        raise ValueError("Invalid calibration output")
    pt.write(path, body, replace)
    if checked(path, pin, cap) != body:
        raise ValueError("Calibration write mismatch")


def score(peak):
    x = peak["depth_snr"]
    if not math.isfinite(x):
        raise ValueError("Non-finite score")
    return float(x) if peak["boxes"] >= D["minimum_observable_boxes"] else -math.inf


def threshold(rows):
    k = D["threshold_descending_rank"]
    eligible = sorted((x for x in rows if math.isfinite(x)), reverse=True)
    if len(eligible) < k:
        raise ValueError("Insufficient eligible calibration draws")
    return eligible[k - 1]


def scored(peaks, limits=None):
    """Drop the exploratory SNR 10 decision. All scoring here uses frozen ranks."""
    for arm in ARMS:
        p = peaks[arm]
        p.pop("trigger", None)
        p.pop("recovered", None)
        value = score(p)
        p["eligible"] = math.isfinite(value)
        if limits is not None:
            p["trigger"] = value > limits[arm]
            if "match" in p:
                p["recovered"] = p["trigger"] and p["match"] and not p["confounded"]
    return peaks


def freeze(base, records, prefix):
    if len(records) != CAL or any(r["case"]["stage"] != "calibration" for r in records):
        raise ValueError("Incomplete calibration")
    thresholds, eligible = {}, {}
    for tic in D["hosts"]:
        group = [r for r in records if r["case"]["tic"] == tic]
        if len(group) != D["per_host_calibration"]:
            raise ValueError("Unbalanced calibration")
        thresholds[str(tic)] = {
            arm: threshold(score(r[arm]) for r in group) for arm in ARMS
        }
        eligible[str(tic)] = {
            arm: sum(math.isfinite(score(r[arm])) for r in group) for arm in ARMS
        }
    return signed(
        base
        | dict(
            completed=CAL,
            prefix_sha256=prefix,
            thresholds=thresholds,
            eligible=eligible,
            rank=D["threshold_descending_rank"],
        )
    )


def exact(k, n):
    interval = binomtest(k, n).proportion_ci(confidence_level=0.95, method="exact")
    return [float(interval.low), float(interval.high)]


def rate(rows):
    n = len(rows)
    out = dict(n=n)
    for arm in ARMS:
        k = sum(r[arm]["trigger"] for r in rows)
        out[arm] = k
        out[arm + "_bounds"] = exact(k, n)
    out["difference_bounds"] = pt.bounds(
        (out["subtracted"] - out["masked"]) / n, n, True
    )
    return out


def analysis(records):
    if len(records) != TOTAL:
        raise ValueError("Incomplete evaluation")
    evaluation = records[CAL:EVAL]
    inj = records[EVAL:]
    cells = []
    for period in pt.CFG["period_bins_d"]:
        for ratio in pt.CFG["radius_ratios"]:
            rows = [
                r
                for r in inj
                if r["case"]["period"] == period and r["case"]["radius_ratio"] == ratio
            ]
            cells.append(
                dict(period=period, radius_ratio=ratio, **pt.tally(rows, True))
            )
    hosts = {}
    for tic in D["hosts"]:
        signs = [r for r in evaluation if r["case"]["tic"] == tic]
        rows = [r for r in inj if r["case"]["tic"] == tic]
        hosts[str(tic)] = dict(evaluation=rate(signs), injections=pt.tally(rows, True))
    return dict(
        hosts=hosts,
        cells=cells,
        pooled=pt.tally(inj, True),
        common=pt.tally([r for r in inj if min(r[a]["observable"] for a in ARMS) >= 3]),
        available=pt.tally([r for r in inj if r["subtracted"]["observable"] >= 3]),
        overlap=pt.tally([r for r in inj if r["overlapping_centers"] > 0]),
        aliases={a: sum(r[a]["period_alias"] is not None for r in inj) for a in ARMS},
        confounded={a: sum(r[a]["confounded"] for r in inj) for a in ARMS},
    )


def stage(n):
    if n < CAL:
        return "calibration"
    if n < EVAL:
        return "evaluation"
    if n < TOTAL:
        return "injection"
    return "complete"


class Progress:
    def __init__(self, base):
        self.base = base
        self.prefix = hashlib.sha256()
        self.records = []
        self.trigger = Counter()
        self.recovered = Counter()
        self.frozen = None
        self.baseline = None
        self.updated = None

    def dependencies(self, i):
        return dict(
            freeze_sha256=self.frozen["sha256"] if i >= CAL else None,
            baseline_sha256=self.baseline["sha256"] if i >= EVAL else None,
        )

    def accept(self, i, case, checkpoint, h):
        expected = self.base | self.dependencies(i) | dict(index=i, stage=case["stage"])
        if (
            any(checkpoint.get(k) != v for k, v in expected.items())
            or checkpoint["data"]["case"] != case
            or len(self.records) != i
        ):
            raise ValueError("Checkpoint identity mismatch")
        self.prefix.update(bytes.fromhex(h))
        record = checkpoint["data"]
        self.records.append(record)
        self.updated = checkpoint["completed"]
        for a in ARMS:
            if CAL <= i < EVAL:
                self.trigger[a] += record[a]["trigger"]
            if i >= EVAL:
                self.recovered[a] += record[a]["recovered"]
        if len(self.records) == CAL:
            self.frozen = freeze(self.base, self.records, self.prefix.hexdigest())

    def summary(self):
        n = len(self.records)
        return signed(
            self.base
            | dict(
                prefix_sha256=self.prefix.hexdigest(),
                completed=n,
                total=TOTAL,
                stage=stage(n),
                calibration=min(n, CAL),
                evaluation=max(0, min(n, EVAL) - CAL),
                injections=max(0, n - EVAL),
                triggers={a: self.trigger[a] for a in ARMS},
                masked=self.recovered["masked"],
                subtracted=self.recovered["subtracted"],
                updated=self.updated,
                thresholds=self.frozen["thresholds"] if self.frozen else None,
                freeze_sha256=self.frozen["sha256"] if self.frozen else None,
                baseline_sha256=self.baseline["sha256"]
                if self.baseline and n > EVAL
                else None,
                limitations=LIMITS,
            )
        )


def resume(folder, key, cases):
    base = ID | dict(recipe=key)
    status = Progress(base)
    previous = folder.parent / "summary.json"
    last = checked(previous) if previous.exists() else None
    if last and (last["recipe"] != key or not 0 <= last["completed"] <= TOTAL):
        raise ValueError(
            "Different calibration recipe. Restore the prior environment or use a fresh directory."
        )
    if last and not last["completed"] and last != status.summary():
        raise ValueError("Initial summary mismatch")
    freeze_path = folder / "freeze.json"
    baseline_path = folder / "baseline.json"
    for i, path in enumerate(sorted((folder / "trials").glob("*.json"))):
        match = re.fullmatch(r"(\d{4})-([0-9a-f]{64})\.json", path.name)
        if not match or int(match.group(1)) != i or i >= TOTAL:
            raise ValueError("Missing or duplicate checkpoint. Restore from backup.")
        if i == EVAL:
            status.baseline = load_baseline(baseline_path, status)
        h = match.group(2)
        status.accept(i, cases[i], checked(path, h, 32768), h)
        if i + 1 == CAL:
            # A kill after the final calibration checkpoint but before publication
            # can leave this derived file missing. Rebuild only identical bytes.
            publish(freeze_path, status.frozen)
        if last and last["completed"] == i + 1 and last != status.summary():
            raise ValueError("Stored progress does not match the trial prefix")
    n = len(status.records)
    if (
        (last and last["completed"] > n)
        or (n < CAL and freeze_path.exists())
        or (n < EVAL and baseline_path.exists())
        or (n < TOTAL and (folder / "final.json").exists())
    ):
        raise ValueError("Incomplete trial history. Restore missing checkpoints.")
    return status


def load_baseline(path, status):
    data = checked(path)
    dependencies = status.base | dict(freeze_sha256=status.frozen["sha256"])
    if any(data.get(k) != v for k, v in dependencies.items()):
        raise ValueError("Wrong baseline dependencies")
    return data


def baseline(folder, status, series, clean):
    path = folder / "baseline.json"
    if path.exists():
        return load_baseline(path, status)
    peaks = {}
    for tic in D["hosts"]:
        if tic not in clean:
            clean[tic] = pt.process(series[tic])[0]
        obs = pt.evaluate(dict(kind="original"), series[tic], clean[tic], None)
        peaks[str(tic)] = scored(obs, status.frozen["thresholds"][str(tic)])
    data = signed(
        status.base | dict(freeze_sha256=status.frozen["sha256"], peaks=peaks)
    )
    publish(path, data)
    return data


def save_progress(folder, status):
    summary = status.summary()
    if summary["completed"] == TOTAL:
        report = signed(
            status.base
            | dict(
                summary=summary,
                completed=TOTAL,
                prefix_sha256=summary["prefix_sha256"],
                freeze_sha256=summary["freeze_sha256"],
                baseline_sha256=summary["baseline_sha256"],
                results_sha256=pt.digest(status.records),
                analysis=analysis(status.records),
            )
        )
        publish(folder / "final.json", report)
    publish(folder.parent / "summary.json", summary, replace=True)


def disk_bytes(folder):
    return sum(
        max(s.st_blocks * 512, s.st_size)
        for s in (p.lstat() for p in folder.rglob("*"))
    )


def guard(output, usage):
    if usage + MIB > D["max_output_mib"] * MIB:
        raise BudgetError("Output budget")
    if shutil.disk_usage(output).free < D["minimum_free_mib"] * MIB:
        raise BudgetError("Disk reserve")
    if psutil.virtual_memory().percent >= D["max_host_memory_percent"]:
        raise BudgetError("Host memory pressure")
    if psutil.Process().memory_info().rss >= D["max_rss_mib"] * MIB:
        raise BudgetError("RSS limit")


def execute(objects, output, steps, stop):
    usage = disk_bytes(output)
    guard(output, usage)
    cases = list(plan())
    if len(cases) != TOTAL:
        raise ValueError("Unexpected case budget")
    inputs, series = pt.load_inputs(objects)
    settings, runtime = identity(inputs)
    key = pt.digest(settings)
    folder = output / key
    trials = folder / "trials"
    if folder.is_symlink() or trials.is_symlink():
        raise ValueError("Unexpected calibration link")
    if (output / "summary.json").exists() and checked(output / "summary.json")[
        "recipe"
    ] != key:
        raise ValueError("Use matching environment or a fresh output directory")
    trials.mkdir(parents=True, exist_ok=True)
    publish(folder / "recipe.json", settings, pin=key)
    status = resume(folder, key, cases)
    save_progress(folder, status)
    start = len(status.records)
    clean = {}
    for i in range(start, min(start + steps, TOTAL)):
        if stop.is_set() or (output / "PAUSE").exists():
            break
        if not i % 128:
            usage = disk_bytes(output)
        guard(output, usage)
        case = cases[i]
        tic = case["tic"]
        tick = time.monotonic()
        if tic not in clean:
            clean[tic] = pt.process(series[tic])[0]
        if i == EVAL:
            status.baseline = baseline(folder, status, series, clean)
        limits = status.frozen["thresholds"][str(tic)] if status.frozen else None
        original = status.baseline["peaks"][str(tic)] if status.baseline else None
        peaks = pt.evaluate(case, series[tic], clean[tic], original)
        record = dict(case=case, **scored(peaks, limits))
        checkpoint = (
            status.base
            | status.dependencies(i)
            | dict(
                index=i,
                stage=case["stage"],
                data=record,
                completed=pt.utc(),
                runtime=runtime,
                elapsed_s=time.monotonic() - tick,
                rss=psutil.Process().memory_info().rss,
            )
        )
        h = pt.digest(checkpoint)
        path = trials / f"{i:04d}-{h}.json"
        publish(path, checkpoint, pin=h, cap=32768)
        usage += max(4096, path.stat().st_blocks * 512)
        status.accept(i, case, checkpoint, h)
        if i + 1 == CAL:
            publish(folder / "freeze.json", status.frozen)
        save_progress(folder, status)
        if not (i + 1) % 50 or i + 1 in (CAL, EVAL, TOTAL):
            print(pt.utc(), i + 1, TOTAL, stage(i + 1), flush=True)
    return len(status.records) - start


def run(objects, output, steps, stop):
    if not 1 <= steps <= TOTAL:
        raise ValueError("Step count outside fixed design")
    output = output.resolve()
    if output.is_relative_to(pt.ROOT / "data") or output.is_relative_to(
        objects.resolve().parent
    ):
        raise ValueError("Keep synthetic outputs outside the live store")
    output.mkdir(parents=True, exist_ok=True)
    if (output / "PAUSE").exists() or stop.is_set():
        return 0
    with (output / "calibration.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return execute(objects, output, steps, stop)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--objects", type=Path, default=pt.ROOT / "data/objects")
    parser.add_argument("--output", type=Path, default=pt.ROOT / "results/calibration")
    parser.add_argument("--steps", type=int, default=TOTAL)
    args = parser.parse_args()
    stop = Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    try:
        print(
            "New calibration checkpoints",
            run(args.objects, args.output, args.steps, stop),
            flush=True,
        )
    except (BudgetError, BlockingIOError) as ex:
        print(ex, flush=True)
        return 75
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
