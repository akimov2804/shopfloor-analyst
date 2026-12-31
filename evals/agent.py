"""The same task for the model: python -m evals.agent --shifts 60 --windows 60

Pass one window to see how the model copes with that level of detail, or several to let it choose.
"""

import argparse

from evals.windows import FIRST_SEED, scenario
from shopfloor.agent import Agent, Model
from shopfloor.aggregate import Shift
from shopfloor.baseline import Baseline
from shopfloor.plant import simulate

QUESTION = "What went wrong during this shift, if anything, and at which station did it start?"

p = argparse.ArgumentParser()
p.add_argument("--shifts", type=int, default=60)
p.add_argument("--windows", type=int, nargs="+", default=[60])
args = p.parse_args()

ordinary = [Shift(simulate(10**6 + i)) for i in range(200)]
baselines = {w: Baseline([s.table(w) for s in ordinary]) for w in args.windows}
agent, right, cause_only, rules, tokens = Agent(Model(), baselines), 0, 0, 0, 0
for seed in range(FIRST_SEED, FIRST_SEED + args.shifts):
    incident = scenario(seed)
    truth = (incident.cause, incident.station) if incident else ("none", None)
    shift = Shift(simulate(seed, incident))
    r = agent.run(shift, QUESTION)
    right += (r["cause"], r["station"]) == truth
    cause_only += r["cause"] == truth[0]
    rules += baselines[args.windows[0]].diagnose(shift.table(args.windows[0])) == truth
    tokens += r["tokens"]
n = args.shifts
print(f"{agent.model.name}, windows {args.windows}, {n} shifts")
print(f"model {right / n:.2f} (cause without station {cause_only / n:.2f}), baseline {rules / n:.2f}, {tokens / n:.0f} tokens per shift")
