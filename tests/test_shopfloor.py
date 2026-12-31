import json
import random

import httpx
import pytest

from shopfloor.agent import Agent, Model, ModelError
from shopfloor.aggregate import METRICS, Shift, as_text
from shopfloor.baseline import Baseline
from shopfloor.plant import SHIFT, STATIONS, Incident, Log, random_incident, simulate


@pytest.fixture(scope="module")
def baseline():
    return Baseline([Shift(simulate(10**6 + i)).table(60) for i in range(60)])


def test_same_seed_same_shift():
    incident = random_incident(random.Random(3))
    assert simulate(3, incident) == simulate(3, incident)


@pytest.mark.parametrize("window", [5, 60, 480])
def test_states_fill_every_window(window):
    for r in Shift(simulate(1, Incident("breakdown", "L1S2", 100, 40))).table(window):
        assert sum(r[m] for m in METRICS[:5]) == pytest.approx(1)


def test_totals_do_not_depend_on_window():
    shift = Shift(simulate(2))
    made = {w: sum(r["parts"] for r in shift.table(w)) for w in (5, 60, 480)}
    down = {w: sum(r["down"] * w for r in shift.table(w)) for w in (5, 60, 480)}
    assert len(set(made.values())) == 1
    assert down[5] == pytest.approx(down[60]) == pytest.approx(down[480])


def test_long_stop_is_shared_between_windows():
    log = Log([("L1S1", "down", 50, 80), ("L1S1", "busy", 80, 120)], [("L1S1", 90, 2, True)], [("L1S1", 10, None)])
    rows = {r["t"]: r for r in Shift(log).table(60) if r["station"] == "L1S1"}
    assert rows[0]["down"] == pytest.approx(10 / 60)
    assert rows[60]["down"] == pytest.approx(20 / 60)
    assert rows[420]["delivery"] == SHIFT - 10  # never arrived


@pytest.mark.parametrize(
    "incident",
    [
        Incident("breakdown", "L1S3", 200, 40),
        Incident("slowdown", "L2S2", 100, 120, 1.6),
        Incident("defects", "L2S4", 100, 150, 0.4),
        Incident("material", "L1S2", 100, 90),
        Incident("transport", None, 100, 120),
    ],
)
def test_baseline_finds_large_incidents(baseline, incident):
    assert baseline.diagnose(Shift(simulate(5, incident)).table(60)) == (incident.cause, incident.station)


def test_breakdown_starves_next_and_blocks_previous():
    r = {x["station"]: x for x in Shift(simulate(5, Incident("breakdown", "L1S2", 180, 60))).table(60) if x["t"] == 180}
    assert r["L1S1"]["blocked"] > 0.5 and r["L1S3"]["starved"] > 0.5
    assert r["L2S1"]["busy"] > 0.7


class Script:
    def __init__(self, *calls):
        self.calls, self.seen = list(calls), []

    def chat(self, messages, tools):
        self.seen = list(messages)
        name, args = self.calls.pop(0)
        if not name:
            return {"content": "I think it is a breakdown"}, 10
        return {"tool_calls": [{"id": "1", "function": {"name": name, "arguments": args}}]}, 10


def test_agent_looks_and_reports(baseline):
    shift = Shift(simulate(1))
    model = Script(
        ("ordinary", '{"window": 60}'),
        ("station", '{"station": "L1S1", "window": 60}'),
        ("report", json.dumps({"cause": "breakdown", "station": "L1S1", "explanation": "down 0.6"})),
    )
    r = Agent(model, {60: baseline}).run(shift, "What happened?")
    assert (r["cause"], r["station"], r["tokens"]) == ("breakdown", "L1S1", 30)
    assert model.seen[-1]["content"].count("L1S1") == SHIFT // 60


def test_agent_mistakes_are_sent_back(baseline):
    model = Script(
        ("overview", '{"window": 7}'),
        ("station", '{"station": "L9", "window": 60}'),
        ("report", '{"cause": "breakdown"}'),
        ("", ""),
        ("report", "not json"),
        ("report", '{"cause": "transport", "station": "L1S1"}'),
    )
    r = Agent(model, {60: baseline}).run(Shift(simulate(1)), "?")
    assert (r["cause"], r["station"]) == ("transport", None)
    errors = [m["content"] for m in model.seen if m["role"] == "tool"]
    assert len(errors) == 4 and all(e.startswith("Error") for e in errors)


def test_agent_stops(baseline):
    model = Script(*[("ordinary", '{"window": 60}')] * 3)
    assert Agent(model, {60: baseline}, max_steps=3).run(Shift(simulate(1)), "?")["cause"] is None


def test_server_error():
    with pytest.raises(ModelError):
        Model(httpx.MockTransport(lambda r: httpx.Response(500))).chat([], [])


def test_text_table():
    lines = as_text(Shift(simulate(1)).table(240)).splitlines()
    assert len(lines) == 1 + 2 * len(STATIONS)
    assert lines[-1].startswith("04:00,L2S4,")
