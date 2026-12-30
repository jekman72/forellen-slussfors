#!/usr/bin/env python3
"""Refresh k167/ski.json: lift hours and events from kabdalis.com for the Kåbdalis welcome page.

The site is rebuilt every 30 minutes, but the timetable is only read once a day:
today's copy is taken from the live site. Any failure keeps the newest copy there is
and always exits 0, so it can never stop the site from being built.

  python3 tools/update_ski.py k167/ski.json
"""
import datetime as dt, json, os, re, subprocess, sys
from zoneinfo import ZoneInfo

LIVE = "https://forellenslussfors.se/k167/ski.json"
SOURCE = "https://www.kabdalis.com/api/pub/unified-schedule?from_date={}&to_date={}&language=sv&smart=true"
TODAY = dt.datetime.now(ZoneInfo("Europe/Stockholm")).date()

TITLES = {  # start of the title -> (Swedish, English)
    "åk pistmaskin": ("Åk pistmaskin, för barn", "Ride a snow groomer, for children"),
    "head skidtest": ("HEAD skidtest vid stolliften", "HEAD ski test at the chairlift"),
    "skidbus": ("Skidbuss, barn 8–12 år", "Ski bus, children aged 8–12"),
    "vinprovning": ("Vinprovning, föranmälan", "Wine tasting, book ahead"),
    "skattjakt": ("Skattjakt på berget, för barn", "Treasure hunt on the mountain, for children"),
    "nyårssupé": ("Nyårssupé i Gamla Krogen, boka bord", "New Year's Eve dinner at Gamla Krogen, book a table"),
}
def title(t):
    t = re.sub(r"[<>&]", "", " ".join(t.split()))
    for k, v in TITLES.items():
        if t.lower().startswith(k): return list(v)
    return [t, t.replace("Afterski med", "Après-ski with").replace("Nattklubb med", "Nightclub with").replace("Afterski", "Après-ski")]
def span(l):
    return [min(p["StartTime"][:5] for p in l), max(p["EndTime"][:5] for p in l)] if l else None
def curl(url):
    return json.loads(subprocess.run(["curl", "-sSf", "-m", "25", url], capture_output=True, check=True).stdout)
def valid(d):
    return isinstance(d, dict) and re.fullmatch(r"\d{4}-\d\d-\d\d", d.get("hamtad", "")) and len(d.get("dagar", [])) >= 1
def fetch():
    to = min(TODAY + dt.timedelta(days=150), dt.date(TODAY.year + (TODAY.month > 5), 5, 31))
    out = []
    for x in curl(SOURCE.format(TODAY, to))["data"]:
        lifts = [p for p in x["PlatsTid"] if p.get("Kategori") == "Liftar" and p["Plats"] != "Magic carpet"]
        day = [p for p in lifts if p["StartTime"] < "17"]; eve = [p for p in lifts if p["StartTime"] >= "17"]
        out.append({"f": x["startDate"], "t": x["endDate"], "dag": span(day), "kv": span(eve),
                    "stol": any(p["Plats"] == "Sittliften" for p in day),
                    "ev": [[e["start_time"][:5], e["end_time"][:5]] + title(e["title"]) for e in (x.get("events") or {}).get("events", [])
                           if not e["title"].startswith("Kvällsskid")]})
    d = {"hamtad": str(TODAY), "auto": 1, "dagar": out}
    if not valid(d): raise ValueError("empty timetable")
    return d
def attempt(what, f):
    try:
        d = f()
        if valid(d): return d
        print("ski:", what, "not usable")
    except Exception as e: print("ski:", what, "failed:", type(e).__name__, str(e)[:120])
def main(path):
    copies = [d for d in (attempt("live copy", lambda: curl(LIVE)), attempt("repo copy", lambda: json.load(open(path)))) if d]
    best = max(copies, key=lambda d: (d["hamtad"], d.get("auto", 0)), default=None)
    if best and best["hamtad"] == str(TODAY) and best.get("auto"): print("ski: already read today")
    else: best = attempt("kabdalis.com", fetch) or best
    if best:
        with open(path + ".new", "w") as f: json.dump(best, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(path + ".new", path); print("ski: using copy from", best["hamtad"], "with", len(best["dagar"]), "periods")
if __name__ == "__main__":
    try: main(sys.argv[1])
    except Exception as e: print("ski: skipped:", type(e).__name__, str(e)[:120])
