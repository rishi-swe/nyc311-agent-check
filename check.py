"""Can a small local LLM turn plain questions about NYC 311 into correct data queries?

The model only chooses filters. Code builds the query, NYC Open Data answers it,
and the count is compared with a hand-written reference. No model judges a model.
"""
import json, re, time, urllib.parse, urllib.request
from collections import Counter
from pathlib import Path

API = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
MODEL = "mlx-community/Qwen2.5-7B-Instruct-4bit"
CACHE = Path("cache.json")
FIELDS = ("complaint_type", "borough", "month")

# (question, expected filters). All counts are for calendar year 2025.
CASES = [
 ("How many illegal parking complaints were there in Queens?", {"complaint_type": "Illegal Parking", "borough": "QUEENS"}),
 ("How many noise complaints from homes did Brooklyn residents file?", {"complaint_type": "Noise - Residential", "borough": "BROOKLYN"}),
 ("How many times did people in the Bronx report no heat or hot water?", {"complaint_type": "HEAT/HOT WATER", "borough": "BRONX"}),
 ("Count blocked driveway complaints in Staten Island.", {"complaint_type": "Blocked Driveway", "borough": "STATEN ISLAND"}),
 ("How many rodent complaints were made in Manhattan?", {"complaint_type": "Rodent", "borough": "MANHATTAN"}),
 ("How many street noise complaints came from Manhattan?", {"complaint_type": "Noise - Street/Sidewalk", "borough": "MANHATTAN"}),
 ("How many heat and hot water complaints were filed in January?", {"complaint_type": "HEAT/HOT WATER", "month": 1}),
 ("How many illegal fireworks complaints were there in July?", {"complaint_type": "Illegal Fireworks", "month": 7}),
 ("How many abandoned vehicle reports came from Queens?", {"complaint_type": "Abandoned Vehicle", "borough": "QUEENS"}),
 ("How many complaints about potholes and street conditions in Brooklyn?", {"complaint_type": "Street Condition", "borough": "BROOKLYN"}),
 ("How many unsanitary condition complaints were filed in the Bronx?", {"complaint_type": "UNSANITARY CONDITION", "borough": "BRONX"}),
 ("How many broken street light complaints were there in Queens?", {"complaint_type": "Street Light Condition", "borough": "QUEENS"}),
 ("How many complaints about loud cars or vehicle noise in Brooklyn in June?", {"complaint_type": "Noise - Vehicle", "borough": "BROOKLYN", "month": 6}),
 ("How many plumbing complaints did Manhattan have?", {"complaint_type": "PLUMBING", "borough": "MANHATTAN"}),
 ("How many water system complaints were made on Staten Island?", {"complaint_type": "Water System", "borough": "STATEN ISLAND"}),
 ("How many complaints were filed in Queens in March, of any kind?", {"borough": "QUEENS", "month": 3}),
 ("How many noise complaints about businesses were there in Manhattan?", {"complaint_type": "Noise - Commercial", "borough": "MANHATTAN"}),
 ("How many paint or plaster complaints came from the Bronx?", {"complaint_type": "PAINT/PLASTER", "borough": "BRONX"}),
 ("How many damaged tree reports were there in Staten Island?", {"complaint_type": "Damaged Tree", "borough": "STATEN ISLAND"}),
 ("How many dirty condition complaints did Brooklyn file in August?", {"complaint_type": "Dirty Condition", "borough": "BROOKLYN", "month": 8}),
]

# Written after reading the first run, before the third prompt was ever run on them.
HELD_OUT = [
 ("How many illegal parking complaints did Brooklyn have?", {"complaint_type": "Illegal Parking", "borough": "BROOKLYN"}),
 ("How many residential noise complaints came from Queens?", {"complaint_type": "Noise - Residential", "borough": "QUEENS"}),
 ("How many rodent sightings were reported in Brooklyn?", {"complaint_type": "Rodent", "borough": "BROOKLYN"}),
 ("How many blocked driveway complaints were there in the Bronx?", {"complaint_type": "Blocked Driveway", "borough": "BRONX"}),
 ("How many heat or hot water complaints did Manhattan file?", {"complaint_type": "HEAT/HOT WATER", "borough": "MANHATTAN"}),
 ("How many damaged tree reports came from Queens?", {"complaint_type": "Damaged Tree", "borough": "QUEENS"}),
 ("How many plumbing problems were reported in the Bronx?", {"complaint_type": "PLUMBING", "borough": "BRONX"}),
 ("How many abandoned vehicles were reported in Brooklyn?", {"complaint_type": "Abandoned Vehicle", "borough": "BROOKLYN"}),
 ("How many illegal parking complaints were filed in May?", {"complaint_type": "Illegal Parking", "month": 5}),
 ("How many complaints of any kind did the Bronx file in February?", {"borough": "BRONX", "month": 2}),
 ("How many dirty condition reports came from Queens in September?", {"complaint_type": "Dirty Condition", "borough": "QUEENS", "month": 9}),
 ("How many street condition complaints were there in Staten Island?", {"complaint_type": "Street Condition", "borough": "STATEN ISLAND"}),
]

def get(params):
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    url = API + "?" + urllib.parse.urlencode(params)
    if url not in cache:
        for attempt in range(4):
            try:
                with urllib.request.urlopen(url, timeout=120) as r:
                    cache[url] = json.load(r)
                break
            except OSError:
                if attempt == 3: raise
                time.sleep(5)
        CACHE.write_text(json.dumps(cache))
    return cache[url]

def count(filters):
    where = ["created_date >= '2025-01-01T00:00:00'", "created_date < '2026-01-01T00:00:00'"]
    for key in ("complaint_type", "borough"):
        if filters.get(key):
            where.append("%s = '%s'" % (key, str(filters[key]).replace("'", "''")))
    if filters.get("month"):
        where.append("date_extract_m(created_date) = %d" % int(filters["month"]))
    return int(get({"$select": "count(*)", "$where": " AND ".join(where)})[0]["count"])

def vocabulary():
    rows = get({"$select": "complaint_type,count(*)", "$group": "complaint_type", "$order": "count desc", "$limit": "80",
                "$where": "created_date >= '2025-01-01T00:00:00' AND created_date < '2026-01-01T00:00:00'"})
    return [r["complaint_type"] for r in rows]

def parse(text):
    """Return the filters from the model's reply, or None if it is not usable."""
    match = re.search(r"\{.*?\}", text, re.S)
    if not match: return None
    try: data = json.loads(match.group(0))
    except json.JSONDecodeError: return None
    out = {k: data[k] for k in FIELDS if data.get(k) not in (None, "")}
    if "month" in out:
        try: out["month"] = int(out["month"])
        except (TypeError, ValueError): return None
        if not 1 <= out["month"] <= 12: return None
    return out

BASE = ("You query NYC 311 service requests for 2025. Reply with only a JSON object with the keys "
        "complaint_type, borough and month (1-12). Omit keys the question does not need.")

def prompts():
    grounded = BASE + ("\nborough is one of: BRONX, BROOKLYN, MANHATTAN, QUEENS, STATEN ISLAND."
                       "\ncomplaint_type must be copied exactly from this list: " + " | ".join(vocabulary()))
    strict = grounded + ("\nInclude month only if the question names a month. Without a month, the question covers the whole year.")
    return {"plain": BASE, "with_vocabulary": grounded, "with_month_rule": strict}

def main():
    from mlx_lm import load, generate
    from mlx_lm.sample_utils import make_sampler
    model, tok = load(MODEL)
    sampler = make_sampler(temp=0.0)
    results = []
    for split, cases in (("first", CASES), ("held_out", HELD_OUT)):
        truth = [count(f) for _, f in cases]
        for name, system in prompts().items():
            for (question, expected), want in zip(cases, truth):
                chat = tok.apply_chat_template([{"role": "system", "content": system}, {"role": "user", "content": question}],
                                               add_generation_prompt=True, tokenize=False)
                reply = generate(model, tok, prompt=chat, max_tokens=120, sampler=sampler, verbose=False)
                filters = parse(reply)
                got = count(filters) if filters is not None else None
                if filters is None: outcome = "unreadable"
                elif got == want and filters == expected: outcome = "correct"
                elif got == 0: outcome = "silent_zero"
                elif got != want: outcome = "wrong_number"
                else: outcome = "right_number_wrong_filters"
                results.append(dict(split=split, prompt=name, question=question, expected=expected,
                                    filters=filters, truth=want, got=got, outcome=outcome))
    Path("results.json").write_text(json.dumps(results, indent=1))
    tally = Counter((r["split"], r["prompt"], r["outcome"]) for r in results)
    for key, n in sorted(tally.items()):
        print(*key, n)

if __name__ == "__main__":
    main()
