# shopfloor-analyst

[На русском](README.ru.md)

An LLM agent that investigates incidents in an assembly shop, and an experiment on how much the data should be aggregated before it sees it.

A raw event log of one shift is thousands of lines, too much for a prompt. If you average it too much, the cause disappears. This project measures where the balance is. The topic comes from my postgraduate research on data aggregation in production logistics. The plant and all the data here are made up.

![Accuracy and table size by window](docs/windows.png)

## Result

1,200 simulated shifts, each with one hidden incident or none. The rule-based baseline has to name both the cause and the station.

| Window | Correct | Table, characters |
|---|---|---|
| 5 min | 59% | 38.1k |
| 15 min | 77% | 13.2k |
| 30 min | 85% | 7.0k |
| **60 min** | **86%** | **3.5k** |
| 120 min | 83% | 1.8k |
| 480 min | 77% | 0.5k |

- **Small windows are not more precise.** In five minutes a two-minute stop and the start of a long breakdown look almost the same, and one bad part out of two is 50% scrap.
- **Large windows hide short incidents.** Breakdowns are found in 74% of cases at 60 minutes and in 50% over the whole shift. Problems with material and transport stay visible at any window.
- **Using every window at once is worse than one good window**: 82%. It misses less, but raises a false alarm on 44% of ordinary shifts.

The best window depends on how long incidents last and how noisy the plant is, so 60 minutes is not a universal number. The method for finding it is what carries over.

## Running it

```bash
pip install -r requirements.txt
python -m shopfloor --no-llm              # one shift: table, diagnosis, truth
```

With a model (Ollama by default, anything OpenAI-compatible works through `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`):

```bash
ollama pull qwen3:8b
python -m shopfloor "Why did output drop on line 1?" --seed 1
```

Repeating the experiment takes about two minutes:

```bash
pip install -r requirements-dev.txt
python -m evals.windows && python -m evals.chart
python -m evals.agent --windows 60        # the same task for the model
```

## How it works

- `plant.py`: the shop in SimPy. Two lines of four stations, small buffers, side stocks, three shared AGVs, random short stops. One of five incidents: breakdown, slowdown, defects, material shortage, transport outage.
- `aggregate.py`: the event log in DuckDB. States that cross a window border are split between windows by time.
- `baseline.py`: compares the worst window of the shift with 300 ordinary shifts. The threshold is set so that about one ordinary shift in ten raises an alarm.
- `agent.py`: the model picks the station and the window through tools, compares them with ordinary shifts and has to finish with a structured report. Invalid calls are returned to it as errors.

The baseline never sees the shifts it is scored on.

## Limitations

- At most one incident per shift. Real ones overlap.
- The baseline looks only at the worst window and ignores how long the deviation lasts. A smarter one would do better on small windows.
- The numbers above are for the baseline. I have not published model results yet.

## Tests

```bash
pytest
```
