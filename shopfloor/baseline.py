"""Diagnosis without a model: compare the worst window of the shift with ordinary shifts."""

from statistics import mean, stdev

from shopfloor.aggregate import METRICS

SIGNS = {"down": "breakdown", "cycle": "slowdown", "scrap": "defects", "delivery": "material"}


def peaks(rows: list[dict]) -> dict:
    """Highest value over the shift for every sign and station."""
    out = {}
    for r in rows:
        for m in SIGNS:
            key = (m, r["station"])
            out[key] = max(out.get(key, 0), r[m] or 0)
    return out


class Baseline:
    def __init__(self, ordinary: list[list[dict]], quantile: float = 0.9):
        """Learns from shifts without incidents, all at the same window size."""
        assert set(SIGNS) <= set(METRICS)
        shifts = [peaks(rows) for rows in ordinary]
        self.norm = {}
        for m in SIGNS:
            values = [v for s in shifts for (name, _), v in s.items() if name == m]
            self.norm[m] = mean(values), stdev(values)
        top = sorted(max(self.scores(rows).values()) for rows in ordinary)
        self.threshold = top[int(quantile * (len(top) - 1))]

    def scores(self, rows: list[dict]) -> dict:
        return {(m, s): (v - self.norm[m][0]) / self.norm[m][1] for (m, s), v in peaks(rows).items()}

    def confidence(self, rows: list[dict]) -> float:
        """Above 1 means worse than nine ordinary shifts out of ten."""
        return max(self.scores(rows).values()) / self.threshold

    def diagnose(self, rows: list[dict]) -> tuple[str, str | None]:
        scores = self.scores(rows)
        (sign, station), best = max(scores.items(), key=lambda x: x[1])
        if best <= self.threshold:
            return "none", None
        # components late at one station: the warehouse is out; late at several: not enough AGVs
        late = [s for (m, s), v in scores.items() if m == "delivery" and v > self.threshold]
        if sign == "delivery" and len(late) >= 3:
            return "transport", None
        return SIGNS[sign], station
