"""Discrete-event model of a made-up assembly shop. Time is in minutes.

Two lines of four stations with small buffers between them. Every part needs a component from
the station's side stock, and a shared AGV fleet brings components from the warehouse.
"""

import random
from dataclasses import dataclass, field

import simpy

STATIONS = [f"L{line}S{n}" for line in (1, 2) for n in (1, 2, 3, 4)]
CAUSES = ("breakdown", "slowdown", "defects", "material", "transport")

WARMUP, SHIFT = 60, 480
CYCLE, BUFFER = 2.0, 4
STOCK, REORDER, LOT = 20, 8, 12
AGVS, TRIP = 3, 5.0


@dataclass(frozen=True)
class Incident:
    cause: str
    station: str | None  # transport hits the whole shop
    start: float
    minutes: float
    size: float = 0.0

    def active(self, t: float) -> bool:
        return self.start <= t < self.start + self.minutes


@dataclass
class Log:
    states: list = field(default_factory=list)  # station, state, start, end
    parts: list = field(default_factory=list)  # station, time, cycle, ok
    deliveries: list = field(default_factory=list)  # station, requested, arrived or None


def random_incident(rng: random.Random) -> Incident:
    cause = rng.choice(CAUSES)
    minutes = {"breakdown": (8, 40), "slowdown": (40, 150), "defects": (40, 150), "material": (40, 90), "transport": (50, 120)}
    size = {"slowdown": (1.25, 1.6), "defects": (0.12, 0.25)}.get(cause, (0, 0))
    length = rng.uniform(*minutes[cause])
    return Incident(
        cause,
        None if cause == "transport" else rng.choice(STATIONS),
        rng.uniform(30, SHIFT - length - 30),
        length,
        rng.uniform(*size),
    )


def simulate(seed: int, incident: Incident | None = None, spread: float = 0.15) -> Log:
    """spread: how unstable operation times are, sigma of the lognormal distribution."""
    rng, env, log = random.Random(seed), simpy.Environment(initial_time=-WARMUP), Log()
    agvs = simpy.PriorityResource(env, AGVS)
    stocks = {s: simpy.Container(env, STOCK, init=STOCK) for s in STATIONS}
    ordered, current = set(), {}

    def hit(cause, station=None):
        return incident and incident.cause == cause and incident.station == station and incident.active(env.now)

    def close(name):
        state, start = current[name]
        if env.now > start:
            log.states.append((name, state, start, env.now))

    def deliver(station):
        requested = env.now
        row = [station, requested, None]
        log.deliveries.append(row)
        while hit("material", station):
            yield env.timeout(1)
        with agvs.request(priority=1) as agv:
            yield agv
            yield env.timeout(rng.uniform(0.7, 1.3) * TRIP)
        row[2] = env.now
        ordered.discard(station)
        yield stocks[station].put(LOT)

    def fleet_outage():
        """Takes two of the three AGVs out of service."""
        if not incident or incident.cause != "transport":
            return
        yield env.timeout(incident.start - env.now)
        taken = [agvs.request(priority=0) for _ in range(AGVS - 1)]
        for request in taken:
            yield request
        yield env.timeout(max(0, incident.start + incident.minutes - env.now))
        for request in taken:
            agvs.release(request)

    def station(name, source, target):
        def during(state, event):
            current[name] = state, env.now
            yield event
            close(name)

        next_stop = env.now + rng.expovariate(1 / 60)
        broken = False
        while True:
            # short stops happen everywhere and all the time, they are the noise to see through
            if env.now >= next_stop:
                yield from during("down", env.timeout(rng.expovariate(1 / 2)))
                next_stop = env.now + rng.expovariate(1 / 60)
            if hit("breakdown", name) and not broken:
                broken = True
                yield from during("down", env.timeout(incident.start + incident.minutes - env.now))
            if source:
                yield from during("starved", source.get(1))
            yield from during("no_material", stocks[name].get(1))
            if stocks[name].level <= REORDER and name not in ordered:
                ordered.add(name)
                env.process(deliver(name))

            cycle = CYCLE * rng.lognormvariate(-(spread**2) / 2, spread) * (incident.size if hit("slowdown", name) else 1)
            yield from during("busy", env.timeout(cycle))
            ok = rng.random() > (incident.size if hit("defects", name) else 0.02)
            log.parts.append((name, env.now, cycle, ok))
            if ok and target:
                yield from during("blocked", target.put(1))

    for line in (1, 2):
        names = [s for s in STATIONS if s.startswith(f"L{line}")]
        buffers = [simpy.Container(env, BUFFER, init=BUFFER // 2) for _ in names[1:]]
        for name, source, target in zip(names, [None, *buffers], [*buffers, None], strict=True):
            env.process(station(name, source, target))
    env.process(fleet_outage())
    env.run(until=SHIFT)
    for name in STATIONS:
        close(name)
    return log
