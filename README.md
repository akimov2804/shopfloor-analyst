# shopfloor-analyst

[На русском](README.ru.md)

An LLM agent that investigates incidents in an assembly shop, and an experiment on how much the data should be aggregated before it sees it.

A raw event log of one shift is thousands of lines, too much for a prompt. If you average it too much, the cause disappears. This project measures where the balance is. It grew out of my postgraduate research on production logistics (see [Background](#background)). The plant and all the data here are made up.

![Accuracy and table size by window](docs/windows.png)

## Result

1,200 simulated shifts for each setting, with one hidden incident or none. The rule-based baseline has to name both the cause and the station.

| Window | Stable operations | Unstable | Very unstable | Table, characters |
|---|---|---|---|---|
| 5 min | 61% | 48% | 48% | 38.2k |
| 15 min | 79% | 61% | 48% | 13.2k |
| 30 min | 85% | 73% | 60% | 7.0k |
| **60 min** | **86%** | **80%** | 64% | **3.5k** |
| 120 min | 83% | 77% | **66%** | 1.8k |
| 480 min | 74% | 69% | 62% | 0.5k |

The three columns differ in how much operation times vary: sigma 0.15, 0.4 and 0.8 of a lognormal distribution with the same mean.

- **Small windows are not more precise.** In five minutes a two-minute stop and the start of a long breakdown look almost the same, and one bad part out of two is 50% scrap.
- **Large windows hide short incidents.** Breakdowns are found in 72% of cases at 60 minutes and in 39% over the whole shift. Problems with material and transport stay visible at any window.
- **Using every window at once is worse than one good window**: 82% against 86%. It misses less, but raises a false alarm on 41% of ordinary shifts.
- **The less stable the operations, the more fine detail costs.** At 15 minutes accuracy drops from 79% to 48%, at 60 from 86% to 64%. A slow station becomes invisible: 99% of cases are found with stable operations and almost none with very unstable ones.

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

Repeating the experiment takes about five minutes:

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

## Background

I worked on aggregation and simulation of production systems at STANKIN. The papers behind this project:

- A. Akimov, S. Grigoriev. *Data aggregation method for performance analysis of production and logistics systems of machine-building enterprises*. Avtomatizatsiya v promyshlennosti, 2025, no. 5, pp. 15-18 (in Russian).
- V. Dolgov, N. Dolgov, A. Akimov, O. Proshkina. *Calculating the assembly cycle with unstable operation times in multi-product manufacturing using simulation and statistics*. Vestnik MSTU STANKIN, 2023, no. 1, pp. 34-41 (in Russian).

The code here was written from scratch, it does not implement the method from the papers and uses no data from them.

## Tests

```bash
pytest
```
