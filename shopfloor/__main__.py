import argparse
import random

from shopfloor.agent import Agent, Model, ModelError
from shopfloor.aggregate import Shift, as_text
from shopfloor.baseline import Baseline
from shopfloor.plant import random_incident, simulate

p = argparse.ArgumentParser(prog="python -m shopfloor", description="Simulate a shift with a hidden incident and find it")
p.add_argument("question", nargs="?", default="Output dropped during this shift. What happened and where did it start?")
p.add_argument("--seed", type=int, default=1)
p.add_argument("--window", type=int, default=60, help="window for the table and the baseline, minutes")
p.add_argument("--no-llm", action="store_true", help="baseline only")
args = p.parse_args()

incident = random_incident(random.Random(args.seed))
shift = Shift(simulate(args.seed, incident))
ordinary = [Shift(simulate(10**6 + i)) for i in range(100)]
baselines = {w: Baseline([s.table(w) for s in ordinary]) for w in {15, 60, 240, args.window}}

if args.no_llm:
    print(as_text(shift.table(args.window)), "\n")
print("baseline:", *(x for x in baselines[args.window].diagnose(shift.table(args.window)) if x))
if not args.no_llm:
    try:
        r = Agent(Model(), baselines).run(shift, args.question)
        print("model:   ", *(x for x in (r["cause"], r["station"]) if x))
        print(f"\n{r['explanation']}\n\n{r['tokens']} tokens")
    except ModelError as e:
        print("model:    not available,", e)
at = f"{int(incident.start) // 60:02}:{int(incident.start) % 60:02}"
print("truth:   ", *(x for x in (incident.cause, incident.station) if x), f"at {at} for {incident.minutes:.0f} min")
