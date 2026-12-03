# NYC 311 agent check

Ask a small local model a plain question about NYC 311 complaints. Does the number that comes back deserve to be believed?

The model (Qwen2.5-7B-Instruct, 4-bit, run locally) only picks three filters: complaint type, borough, month. Code builds the query, [NYC Open Data](https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2010-to-Present/erm2-nwe9) answers it for calendar year 2025, and the count is compared with a hand-written reference. No model grades another model.

## Results (correct answers)

| Instructions given to the model | First 20 questions | 12 held-out questions |
|---|---|---|
| Only the three field names | 1 / 20 | 1 / 12 |
| Plus the real complaint type and borough values | 7 / 20 | 5 / 12 |
| Plus "include month only if the question names one" | 20 / 20 | 12 / 12 |

**What went wrong**
- Without the real values, most queries matched nothing and returned **0** (for example `Queens` where the data says `QUEENS`).
- With the real values, the model still **made up a month**, usually January, when the question named none. The answer looks believable and is far too small: 17,849 illegal parking complaints in Brooklyn instead of 228,558.

The second failure is the one to watch for. A zero gets noticed; a plausible number does not.

## Limits
- 32 questions, all counting questions in a similar style, all written by one person with AI help.
- The third instruction was written after seeing the first run. The 12 held-out questions were written before it ran on them, but they resemble the first 20.
- One model, one run, temperature 0.
- A perfect score here does not mean the agent is reliable on other kinds of questions.

## Run it
Needs an Apple Silicon Mac.

```
python3 -m venv .venv && .venv/bin/pip install mlx-lm pytest
.venv/bin/pytest -q
.venv/bin/python check.py
```

`results.json` holds every question, the filters the model chose and both counts. Counts can shift if the city updates records.

Built in December 2026 with help from an AI coding assistant.
