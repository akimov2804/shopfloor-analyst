"""How the window size affects diagnosis. No model needed: python -m evals.windows"""

import argparse
import json
import random
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from shopfloor.aggregate import Shift, as_text
from shopfloor.baseline import Baseline
from shopfloor.plant import random_incident, simulate

WINDOWS = [5, 10, 15, 30, 60, 120, 240, 480]
FIRST_SEED = 12_000


def scenario(seed: int):
    """Every sixth shift is an ordinary one."""
    return None if seed % 6 == 0 else random_incident(random.Random(seed))


def tables(args):
    seed, incident, spread = args
    shift = Shift(simulate(seed, incident, spread))
    return {w: shift.table(w) for w in WINDOWS}


def run(n_shifts: int, n_ordinary: int, spread: float) -> list[dict]:
    # seeds do not overlap: the baseline never sees the shifts it is scored on
    cases = [(seed, scenario(seed)) for seed in range(FIRST_SEED, FIRST_SEED + n_shifts)]
    with ProcessPoolExecutor() as pool:
        ordinary = list(pool.map(tables, [(10**6 + i, None, spread) for i in range(n_ordinary)], chunksize=10))
        shifts = list(pool.map(tables, [(*c, spread) for c in cases], chunksize=10))

    baselines = {w: Baseline([t[w] for t in ordinary]) for w in WINDOWS}

    def best_window(t):
        """Try every window and trust the one where the shift stands out most."""
        w = max(WINDOWS, key=lambda w: baselines[w].confidence(t[w]))
        return baselines[w].diagnose(t[w])

    report = []
    methods = {w: (lambda t, w=w: baselines[w].diagnose(t[w])) for w in WINDOWS} | {"all": best_window}
    for name, diagnose in methods.items():
        right, total = Counter(), Counter()
        for (_, incident), t in zip(cases, shifts, strict=True):
            truth = (incident.cause, incident.station) if incident else ("none", None)
            total[truth[0]] += 1
            right[truth[0]] += diagnose(t) == truth
        size = sum(len(as_text(t[w])) for t in shifts for w in (WINDOWS if name == "all" else [name])) / len(shifts)
        row = {
            "spread": spread,
            "window": name,
            "accuracy": sum(right.values()) / len(cases),
            "chars": round(size),
            "by_cause": {c: right[c] / total[c] for c in sorted(total)},
            "cases": dict(total),
        }
        report.append(row)
        by_cause = "  ".join(f"{c} {v:.2f}" for c, v in row["by_cause"].items())
        print(f"{name!s:>4}  {row['accuracy']:.2f}  {size / 1000:5.1f}k chars  {by_cause}")
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--shifts", type=int, default=1200)
    p.add_argument("--ordinary", type=int, default=300)
    p.add_argument("--spread", type=float, nargs="+", default=[0.15, 0.4, 0.8], help="how unstable operation times are")
    p.add_argument("--out", type=Path, default=Path("evals/windows.json"))
    args = p.parse_args()
    report = []
    for spread in args.spread:
        print(f"operation time spread {spread}")
        report += run(args.shifts, args.ordinary, spread)
    args.out.write_text(json.dumps(report, indent=1), "utf-8")


if __name__ == "__main__":
    main()
