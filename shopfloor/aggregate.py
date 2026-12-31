"""Event log to a table with one row per station and time window."""

import duckdb

from shopfloor.plant import SHIFT, STATIONS, Log

METRICS = ["busy", "down", "starved", "blocked", "no_material", "parts", "cycle", "scrap", "delivery"]

# A state may cross a window border, so each window gets only its own share of it.
# Averaging the raw durations instead would credit a 40-minute stop to a single window.
SQL = """
WITH windows AS (
    SELECT station, w * $size AS t, least((w + 1) * $size, $shift) AS t_end
    FROM (SELECT unnest($stations) AS station), range(CAST(ceil($shift / $size) AS INT)) r(w)
), shares AS (
    SELECT w.station, w.t, s.state, sum(least(s.t1, w.t_end) - greatest(s.t0, w.t)) / any_value(w.t_end - w.t) AS share
    FROM windows w JOIN states s ON s.station = w.station AND s.t0 < w.t_end AND s.t1 > w.t
    GROUP BY ALL
), states_wide AS (
    SELECT station, t, {states} FROM shares GROUP BY ALL
), made AS (
    SELECT w.station, w.t, count(*) AS parts, avg(cycle) AS cycle, avg(CASE WHEN ok THEN 0 ELSE 1 END) AS scrap
    FROM windows w JOIN parts p ON p.station = w.station AND p.t >= w.t AND p.t < w.t_end
    GROUP BY ALL
), delivered AS (
    -- a delivery that never came counts as waiting until the end of the shift
    SELECT w.station, w.t, avg(coalesce(arrived, $shift) - requested) AS delivery
    FROM windows w JOIN deliveries d ON d.station = w.station
        AND least(coalesce(arrived, $shift), $shift - 0.001) >= w.t AND least(coalesce(arrived, $shift), $shift - 0.001) < w.t_end
    GROUP BY ALL
)
SELECT w.t, w.station, coalesce(busy, 0), coalesce(down, 0), coalesce(starved, 0), coalesce(blocked, 0),
       coalesce(no_material, 0), coalesce(parts, 0), cycle, scrap, delivery
FROM windows w
LEFT JOIN states_wide USING (station, t) LEFT JOIN made USING (station, t) LEFT JOIN delivered USING (station, t)
ORDER BY w.t, w.station
""".replace("{states}", ", ".join(f"sum(share) FILTER (state = '{s}') AS {s}" for s in METRICS[:5]))


class Shift:
    """One shift in an in-memory database."""

    def __init__(self, log: Log):
        self.db = duckdb.connect()
        self.db.execute("SET threads = 1")
        for name, columns, rows in (
            ("states", "station TEXT, state TEXT, t0 DOUBLE, t1 DOUBLE", log.states),
            ("parts", "station TEXT, t DOUBLE, cycle DOUBLE, ok BOOLEAN", log.parts),
            ("deliveries", "station TEXT, requested DOUBLE, arrived DOUBLE", log.deliveries),
        ):
            self.db.execute(f"CREATE TABLE {name} ({columns})")
            columns = list(zip(*rows, strict=True))
            marks = ", ".join(f"unnest(${n})" for n in range(1, len(columns) + 1))
            self.db.execute(f"INSERT INTO {name} SELECT {marks}", [list(c) for c in columns])

    def table(self, minutes: int) -> list[dict]:
        rows = self.db.execute(SQL, {"size": minutes, "shift": SHIFT, "stations": STATIONS}).fetchall()
        return [dict(zip(["t", "station", *METRICS], row, strict=True)) for row in rows]


def as_text(rows: list[dict]) -> str:
    """Compact CSV, this is what the model reads."""
    out = ["time,station," + ",".join(METRICS)]
    for r in rows:
        cells = ["" if r[m] is None else f"{r[m]:.0f}" if m == "parts" else f"{r[m]:.2f}" for m in METRICS]
        out.append(f"{int(r['t']) // 60:02}:{int(r['t']) % 60:02},{r['station']}," + ",".join(cells))
    return "\n".join(out)
