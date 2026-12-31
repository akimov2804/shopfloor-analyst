"""The same task for the model: python -m evals.agent --shifts 60 --windows 60

Pass one window to see how the model copes with that level of detail, or several to let it choose.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from evals.windows import FIRST_SEED, scenario
from shopfloor.agent import Agent, Model, ModelError
from shopfloor.aggregate import Shift
from shopfloor.baseline import Baseline
from shopfloor.plant import simulate

QUESTION = "What went wrong during this shift, if anything, and at which station did it start?"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--shifts", type=int, default=60)
    p.add_argument("--windows", type=int, nargs="+", default=[60])
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--out", type=Path, help="save every answer as JSON")
    args = p.parse_args()

    ordinary = [Shift(simulate(10**6 + i)) for i in range(300)]
    baselines = {w: Baseline([s.table(w) for s in ordinary]) for w in args.windows}
    agent = Agent(Model(), baselines)

    def solve(seed):
        incident = scenario(seed)
        truth = (incident.cause, incident.station) if incident else ("none", None)
        shift = Shift(simulate(seed, incident))
        rules = baselines[args.windows[0]].diagnose(shift.table(args.windows[0]))
        for attempt in range(3):
            try:
                answer = agent.run(shift, QUESTION)
                break
            except ModelError as e:
                answer = {"cause": None, "station": None, "explanation": "", "tokens": 0, "error": str(e)}
                print(f"shift {seed}, attempt {attempt + 1}: {e}", flush=True)
        right = (answer["cause"], answer["station"]) == truth
        print(f"shift {seed}: truth {truth}, model {(answer['cause'], answer['station'])}", "ok" if right else "", flush=True)
        return {"seed": seed, "truth": truth, "rules": rules, "right": right, "rules_right": rules == truth, **answer}

    with ThreadPoolExecutor(args.workers) as pool:
        rows = list(pool.map(solve, range(FIRST_SEED, FIRST_SEED + args.shifts)))
    # a failed request says nothing about the model, so such shifts are reported apart
    done = [r for r in rows if "error" not in r]
    if args.out:
        args.out.write_text(
            json.dumps({"model": agent.model.name, "windows": args.windows, "shifts": rows}, ensure_ascii=False, indent=1), "utf-8"
        )
    print(f"\n{agent.model.name}, windows {args.windows}: {len(done)} shifts, {len(rows) - len(done)} failed requests")
    if done:
        n = len(done)
        cause = sum(r["cause"] == r["truth"][0] for r in done)
        print(
            f"model {sum(r['right'] for r in done) / n:.2f} (cause without station {cause / n:.2f}), "
            f"rules {sum(r['rules_right'] for r in done) / n:.2f}, {sum(r['tokens'] for r in done) / n:.0f} tokens per shift"
        )


if __name__ == "__main__":
    main()
