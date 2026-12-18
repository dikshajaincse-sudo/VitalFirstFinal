"""Replay held-out synthetic OPD days. No imports from the live database."""

import csv
import json
import math
from collections import defaultdict
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from statistics import mean, median

import simpy

ROOT = Path(__file__).resolve().parents[1] / "model-output"
REPLAY = ROOT / "h1-replay.json"
# Upper ends of the teaching rubric time targets. Abstentions enter staff review.
TARGET = {1: 0, 2: 15, 3: 60, 4: 120, 5: None, 0: 0}


def prepare(pack):
    def read(file):
        with file.open(encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))

    forecast = {r["visit_id"]: r["triage_level"] for r in read(ROOT / "validation/combined.csv")}
    truth = {r["visit_id"]: int(r["true_emergency"]) for r in read(ROOT / "validation/truth.csv")}
    assert forecast.keys() == truth.keys()
    days = defaultdict(list)
    arrivals = read(pack / "data/arrival_log.csv")
    assert len(arrivals) == len({r["visit_id"] for r in arrivals}) == 30327
    for row in arrivals:
        key = row["visit_id"]
        if key not in forecast:
            continue
        day = row["opd_date"]
        opening = datetime.fromisoformat(day + "T08:00:00")

        def seconds(name):
            return int((datetime.fromisoformat(row[name]) - opening).total_seconds())

        level = forecast[key]
        days[day].append(
            [
                seconds("arrival_ts"),
                int(row["token_no"]),
                round(60 * float(row["consult_minutes"])),
                0 if level == "ABSTAIN" else int(level),
                seconds("fcfs_consult_start_ts"),
                truth[key],
            ]
        )
    assert sum(map(len, days.values())) == len(forecast)
    REPLAY.write_text(json.dumps(days))


def day_run(rows, count, priority):
    env = simpy.Environment()
    pending = []
    starts = {}
    peak = 0
    available = count

    def rank(case):
        arrived, token, _, level = case[:4]
        # Keep immediate cases first. Promote older routine visits one band per hour.
        band = level if level <= 2 else max(2, level - int((env.now - arrived) // 3600))
        return (band, arrived, token) if priority else (arrived, token)

    def service(case):
        nonlocal available
        yield env.timeout(case[2])
        available += 1
        env.process(dispatch())

    def dispatch():
        nonlocal available, peak
        yield env.timeout(0)
        while available and pending:
            case = min(pending, key=rank)
            pending.remove(case)
            available -= 1
            starts[case[1]] = env.now
            env.process(service(case))
        peak = max(peak, len(pending))

    def arrival(case):
        yield env.timeout(case[0])
        pending.append(case)
        env.process(dispatch())

    for case in sorted(rows):
        env.process(arrival(case))
    env.run()
    assert len(starts) == len(rows)
    return starts, peak, env.now


def stats(values):
    ordered = sorted(values)
    return (
        dict(
            mean=round(mean(values), 3),
            maximum=round(max(values), 3),
            median=round(median(values), 3),
            p95=round(ordered[math.ceil(0.95 * len(values)) - 1], 3),
        )
        if values
        else None
    )


def run(days, count, priority):
    by_level = defaultdict(list)
    waits = []
    emergencies = []
    backlog = duration = busy = overdue = review = mismatches = largest = 0
    for rows in days.values():
        starts, peak, end = day_run(rows, count, priority)
        backlog = max(backlog, peak)
        duration += end
        for arrived, token, seconds, level, reference, critical in rows:
            busy += seconds
            wait = (starts[token] - arrived) / 60
            waits.append(wait)
            by_level[level].append(wait)
            if critical:
                emergencies.append(wait)
            if level == 0:
                review += 1
            if TARGET[level] is not None and wait > TARGET[level]:
                overdue += 1
            if count == 2 and not priority:
                delta = abs(starts[token] - reference)
                mismatches += int(delta > 0)
                largest = max(largest, delta)
    return dict(
        doctors=count,
        policy="dynamic" if priority else "arrival",
        visits=len(waits),
        review=review,
        emergencies=len(emergencies),
        by_level={str(k): stats(v) for k, v in by_level.items()},
        critical_mean_minutes=stats(emergencies)["mean"] if emergencies else None,
        emergency_minutes=stats(emergencies),
        overall_minutes=stats(waits),
        peak_backlog=backlog,
        visits_per_hour=round(len(waits) * 3600 / duration, 3),
        utilization=round(busy / (count * duration), 5),
        overdue_visits=overdue,
        unserved_critical=0 if len(waits) == sum(map(len, days.values())) else None,
        fcfs_discrepancies=mismatches if count == 2 and not priority else None,
        max_difference_seconds=largest if count == 2 and not priority else None,
    )


@lru_cache(maxsize=10)
def pair(count):
    days = json.loads(REPLAY.read_text())
    return compare_days(days, count)


def experiment(counts, volume, surge):
    days = json.loads(REPLAY.read_text())
    for date, rows in days.items():
        ordered = sorted(rows)
        size = round(len(rows) * volume / 100)
        # Uniform time-order sampling or replication, independent of outcomes.
        days[date] = [
            [round(row[0] / surge), i, *row[2:]]
            for i in range(size)
            for row in [ordered[i * len(rows) // size]]
        ]
    results = [item for count in counts for item in compare_days(days, count)]
    if volume != 100 or surge != 1:
        for item in results:
            item["fcfs_discrepancies"] = item["max_difference_seconds"] = None
    return {"results": results}


def compare_days(days, count):
    a, b = run(days, count, False), run(days, count, True)
    b["percent_reduction"] = {}
    for field in ("emergency_minutes", "overall_minutes"):
        for name in ("mean", "median", "p95"):
            old = a[field][name] if a[field] else None
            b["percent_reduction"][field + "_" + name] = (
                round(100 * (old - b[field][name]) / old, 2) if old else None
            )
    return a, b


if __name__ == "__main__":
    import sys

    prepare(Path(sys.argv[1]))
    results = [item for count in (2, 1) for item in pair(count)]
    Path("docs/h1-simulation.json").write_text(json.dumps(results, indent=2))
    print(results[:2])
