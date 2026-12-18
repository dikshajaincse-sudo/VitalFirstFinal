from dataclasses import dataclass
from random import Random

import simpy

from .h1_simulation import REPLAY, pair

FIXTURES = {
    "demo_day": ("Synthetic OPD day", 30, 3),
    "arrival_surge": ("Synthetic arrival surge", 48, 2),
}


@dataclass(frozen=True)
class Arrival:
    index: int
    minute: int
    consultation_minutes: int
    review_minutes: int
    critical: bool


def scenario(fixture_code, seed):
    _, visits, spacing = FIXTURES[fixture_code]
    rng = Random(seed)
    elapsed = 0
    arrivals = []
    for index in range(visits):
        elapsed += rng.randrange(spacing + 1)
        critical = index % 7 == 4
        arrivals.append(
            Arrival(index, elapsed, rng.randint(7, 13), 12 if critical else 40, critical)
        )
    return tuple(arrivals)


def run(arrivals, count, policy, *, department=False):
    env = simpy.Environment()
    doctors = simpy.PriorityResource(env, capacity=count)
    starts = {}

    def consult(case):
        yield env.timeout(case.minute)
        priority = (0 if case.critical else 1) if policy == "dynamic" else 0
        with doctors.request(priority=(priority, case.minute, case.index)) as request:
            yield request
            starts[case.index] = env.now
            yield env.timeout(case.consultation_minutes)

    for arrival in arrivals:
        env.process(consult(arrival))
    horizon = arrivals[-1].minute + 90
    env.run(until=horizon)
    waits = [
        starts[case.index] - case.minute
        for case in arrivals
        if case.critical and case.index in starts
    ]
    overdue = sum(
        starts.get(case.index, horizon) - case.minute > case.review_minutes for case in arrivals
    )
    critical = sum(case.critical for case in arrivals)
    if department:
        delays = [starts[c.index] - c.minute for c in arrivals if c.index in starts]
        return dict(
            arrivals=len(arrivals),
            emergency=critical,
            queue=len(doctors.queue),
            available=count - doctors.count,
            mean_wait=round(sum(delays) / len(delays), 2) if delays else None,
        )
    return dict(
        doctors=count,
        policy=policy,
        critical_mean_minutes=round(sum(waits) / len(waits), 2) if waits else None,
        overdue_visits=overdue,
        unserved_critical=critical - len(waits),
    )


if REPLAY.is_file():
    FIXTURES["h1_validation"] = ("H1 · 26–29 August, held-out arrivals", 0, 0)


def compare(fixture_code, counts, seed):
    if fixture_code == "h1_validation":
        return {"results": [row for count in counts for row in pair(count)]}
    arrivals = scenario(fixture_code, seed)
    return {
        "results": [
            run(arrivals, count, policy) for count in counts for policy in ("arrival", "dynamic")
        ]
    }


def department_runs(counts, seed, volume, surge):
    # Use one synthetic stream per department, shared across all policy/staffing runs.
    output = []
    for offset, (name, fixture) in enumerate(
        (
            ("General Medicine", "arrival_surge"),
            ("Paediatrics", "demo_day"),
            ("General Surgery", "demo_day"),
        )
    ):
        source = scenario(fixture, seed + offset)
        size = round(len(source) * volume / 100)
        arrivals = tuple(
            Arrival(i, c.minute / surge, c.consultation_minutes, c.review_minutes, c.critical)
            for i in range(size)
            for c in [source[i * len(source) // size]]
        )
        for count in counts:
            for policy in ("arrival", "dynamic"):
                output.append(
                    dict(
                        department=name,
                        doctors=count,
                        policy=policy,
                        **run(arrivals, count, policy, department=True),
                    )
                )
    return output
