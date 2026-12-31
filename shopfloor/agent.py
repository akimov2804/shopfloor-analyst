"""The model looks at aggregates through tools and must finish with a structured report."""

import json
import os

import httpx

from shopfloor.aggregate import Shift, as_text
from shopfloor.plant import AGVS, CAUSES, CYCLE, STATIONS

SYSTEM = f"""You investigate one 8-hour shift of an assembly shop. Times are hh:mm from the start of the shift.

Two lines, L1 and L2, four stations each (S1 to S4), small buffers between them. Every part needs a component from the station's
own stock, which {AGVS} shared AGVs refill from the warehouse. Normal cycle is {CYCLE:.0f} minutes.

Columns: shares of time busy, down, starved (nothing from the previous station), blocked (next buffer full), no_material (own stock
empty); parts made; cycle, average minutes; scrap, share of bad parts; delivery, average minutes from order to arrival.

At most one incident happened: breakdown (long stop), slowdown (longer cycle), defects (more scrap), material (the warehouse ran out
of one station's component), transport (AGVs out of service, the whole shop waits), or none. Short stops are normal.
Starved and blocked are usually consequences: look for the station where the trouble started.
Compare with ordinary shifts before you decide, then call report exactly once. Quote only numbers you have seen."""


def tool(name, description, **properties):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": list(properties)},
        },
    }


class ModelError(Exception):
    pass


class Model:
    def __init__(self, transport=None):
        key = os.getenv("LLM_API_KEY")
        self.name = os.getenv("LLM_MODEL", "qwen3:8b")
        self.http = httpx.Client(
            base_url=os.getenv("LLM_BASE_URL", "http://localhost:11434/v1").rstrip("/"),
            headers={"Authorization": f"Bearer {key}"} if key else {},
            timeout=180,
            transport=transport,
        )

    def chat(self, messages, tools) -> tuple[dict, int]:
        try:
            r = self.http.post("/chat/completions", json={"model": self.name, "messages": messages, "tools": tools, "temperature": 0})
            r.raise_for_status()
            data = r.json()
            return data["choices"][0]["message"], (data.get("usage") or {}).get("total_tokens", 0)
        except (httpx.HTTPError, ValueError, LookupError) as e:
            raise ModelError(f"{type(e).__name__}: {e}") from e


class Agent:
    def __init__(self, model, baselines: dict, max_steps: int = 8):
        """baselines: window size -> Baseline, they know what ordinary shifts look like."""
        self.model, self.baselines, self.max_steps = model, baselines, max_steps
        window = {"type": "integer", "enum": sorted(baselines), "description": "window size in minutes"}
        self.tools = [
            tool("overview", "All stations for the whole shift. Small windows make a long table.", window=window),
            tool("station", "One station for the whole shift.", station={"type": "string", "enum": STATIONS}, window=window),
            tool("ordinary", "Typical worst window of an ordinary shift: mean and spread for each sign.", window=window),
            tool(
                "report",
                "Final answer.",
                cause={"type": "string", "enum": [*CAUSES, "none"]},
                station={"type": "string", "description": "station id, or empty for transport and none"},
                explanation={"type": "string", "description": "two or three sentences with the numbers that prove it"},
            ),
        ]

    def run(self, shift: Shift, question: str) -> dict:
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
        tokens = 0
        for _ in range(self.max_steps):
            reply, used = self.model.chat(messages, self.tools)
            tokens += used
            calls = reply.get("tool_calls") or []
            messages.append({"role": "assistant", "content": reply.get("content") or "", **({"tool_calls": calls} if calls else {})})
            if not calls:
                messages.append({"role": "user", "content": "Finish with the report tool."})
            for call in calls:
                name = call["function"]["name"]
                try:
                    args = json.loads(call["function"].get("arguments") or "{}")
                    if name == "report":
                        return {**self.check(args), "tokens": tokens}
                    result = self.look(shift, name, args)
                except (ValueError, KeyError, TypeError, AttributeError) as e:
                    result = f"Error: {e}"
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
        return {"cause": None, "station": None, "explanation": "No report within the step limit.", "tokens": tokens}

    @staticmethod
    def check(args: dict) -> dict:
        cause, station = args["cause"], args.get("station") or None
        if cause not in (*CAUSES, "none"):
            raise ValueError(f"unknown cause {cause}")
        if cause in ("transport", "none"):
            station = None
        elif station not in STATIONS:
            raise ValueError(f"{cause} needs a station: {', '.join(STATIONS)}")
        return {"cause": cause, "station": station, "explanation": str(args.get("explanation", ""))}

    def look(self, shift: Shift, name: str, args: dict) -> str:
        window = int(args["window"])
        if window not in self.baselines:
            raise ValueError(f"window must be one of {sorted(self.baselines)}")
        if name == "overview":
            return as_text(shift.table(window))
        if name == "station":
            if args["station"] not in STATIONS:
                raise ValueError(f"unknown station {args['station']}")
            return as_text([r for r in shift.table(window) if r["station"] == args["station"]])
        if name == "ordinary":
            norm = self.baselines[window].norm
            return "\n".join(f"{m}: {avg:.2f} ± {spread:.2f}" for m, (avg, spread) in norm.items())
        raise ValueError(f"unknown tool {name}")
