#!/usr/bin/env python3
"""Short Swedish summary of yesterday's visits to forellenslussfors.se from
Cloudflare Web Analytics, for a daily push notification.

Token: a Cloudflare API token with Account > Account Analytics > Read, stored
in private/cloudflare_token (chmod 600, never published).

Usage:  python3 tools/daily_stats.py            # yesterday, print only
        python3 tools/daily_stats.py 2026-11-22 # a given day
        python3 tools/daily_stats.py --push     # also send to the ntfy topic in private/ntfy_topic
"""
import datetime as dt
import json
import os
import ssl
import sys
import time
import urllib.request
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACCOUNT = "817bbf005400304d46e1f931cf574253"
HOST = "forellenslussfors.se"
TOKEN_FILE = os.path.join(ROOT, "private", "cloudflare_token")
TOPIC_FILE = os.path.join(ROOT, "private", "ntfy_topic")

COUNTRY_SV = {"SE": "Sverige", "LV": "Lettland", "LT": "Litauen", "EE": "Estland", "FI": "Finland",
              "NO": "Norge", "DE": "Tyskland", "PL": "Polen", "GB": "Storbritannien", "NL": "Nederländerna",
              "US": "USA", "DK": "Danmark", "CZ": "Tjeckien", "FR": "Frankrike"}


def ctx():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        pass
    for p in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt"):
        if os.path.exists(p):
            return ssl.create_default_context(cafile=p)
    return ssl.create_default_context()


def gql(token, query, variables):
    req = urllib.request.Request(
        "https://api.cloudflare.com/client/v4/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30, context=ctx()) as r:
        out = json.load(r)
    if out.get("errors"):
        raise RuntimeError(out["errors"][0].get("message", "GraphQL error"))
    return out["data"]["viewer"]["accounts"][0]


# One day per request: over a longer range Cloudflare may answer from a very coarse
# sample (1 in 1000), which made most days look like 0 visits.
Q = """query($acc: String!, $day: Date!, $host: String!) {
  viewer { accounts(filter: {accountTag: $acc}) {
    total: rumPageloadEventsAdaptiveGroups(limit: 1, filter: {date: $day, requestHost: $host}) {
      count sum { visits } avg { sampleInterval } }
    detail: rumPageloadEventsAdaptiveGroups(limit: 1000, filter: {date: $day, requestHost: $host}) {
      count sum { visits } dimensions { countryName refererHost requestPath deviceType } }
  } } }"""
MAX_SAMPLE = 20  # coarser than 1 in 20 is too rough to report


def fetch_day(token, day, tries=1):
    """(visits, page views, detail rows) for one day, or None if there is no usable answer."""
    for i in range(tries):
        if i: time.sleep(15)
        acc = gql(token, Q, {"acc": ACCOUNT, "day": day.isoformat(), "host": HOST})
        t = acc["total"]
        if t and t[0]["count"] and t[0]["avg"]["sampleInterval"] <= MAX_SAMPLE:
            return t[0]["sum"]["visits"], t[0]["count"], acc["detail"]
    return None


def push(text):
    """Send the summary to the private ntfy topic (title ASCII, body UTF-8)."""
    topic = open(TOPIC_FILE).read().strip()
    req = urllib.request.Request("https://ntfy.sh/" + topic, data=text.encode("utf-8"),
                                 headers={"Title": "Forellen", "Tags": "fishing_pole_and_fish"})
    with urllib.request.urlopen(req, timeout=30, context=ctx()) as r:
        return r.status


ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
PUSH = "--push" in sys.argv


def main():
    day = dt.date.fromisoformat(ARGS[0]) if ARGS else dt.date.today() - dt.timedelta(days=1)
    token = open(TOKEN_FILE).read().strip()
    got = fetch_day(token, day, tries=3)
    prev = [r[0] for r in (fetch_day(token, day - dt.timedelta(days=i)) for i in range(1, 8)) if r]
    if got is None:  # nothing came back: say so instead of claiming 0 visits
        text = f"{day.strftime('%-d/%-m')}: Cloudflare gav inga siffror (0 besök eller fel i mätningen)"
        print(text)
        if PUSH: push(text)
        return
    visits, views, detail = got
    avg = sum(prev) / len(prev) if prev else 0

    c_country, c_ref, c_path, c_lang, c_dev = Counter(), Counter(), Counter(), Counter(), Counter()
    for g in detail:
        d, v = g["dimensions"], g["count"]  # page views, so details show even without "visits"
        c_country[COUNTRY_SV.get(d["countryName"], d["countryName"] or "?")] += v
        ref = (d["refererHost"] or "direkt").replace("www.", "")
        if HOST in ref: continue
        if "facebook" in ref or ref.startswith("l.facebook") or ref == "fb.com": ref = "Facebook"
        c_ref[ref] += v
        p = d["requestPath"] or "/"
        if p.startswith("/go/"): c_path["FB " + p.strip("/").split("/")[1]] += v
        elif p.startswith("/lv"): c_lang["lettiska"] += v
        elif p.startswith("/lt"): c_lang["litauiska"] += v
        elif p.startswith("/pl"): c_lang["polska"] += v
        elif p.startswith("/sv"): c_lang["svenska"] += v
        elif p.startswith("/de"): c_lang["tyska"] += v
        c_dev["mobil" if (d["deviceType"] or "").lower() == "mobile" else "dator"] += v

    def top(c, n=3): return ", ".join(f"{k} {v}" for k, v in c.most_common(n)) or "-"
    trend = "" if avg == 0 else f" (snitt {len(prev)} d: {avg:.0f})"
    lines = [f"{day.strftime('%-d/%-m')}: {visits} besök, {views} sidvisningar{trend}"]
    if views:
        lines.append("Länder: " + top(c_country))
        lines.append("Från: " + top(c_ref))
        if c_lang: lines.append("Språksidor: " + top(c_lang))
        extra = []
        if c_path: extra.append("via " + top(c_path, 3) + " länk")
        extra.append(top(c_dev, 2))
        lines.append(" · ".join(extra))
    text = "\n".join(lines)
    print(text)
    if PUSH:
        push(text)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        msg = ("Statistik saknas: ingen Cloudflare-nyckel" if isinstance(e, FileNotFoundError)
               else f"Statistik kunde inte hämtas ({e.__class__.__name__}: {e})")[:200]
        print(msg)
        if PUSH:
            try: push(msg)
            except Exception: pass
        sys.exit(1)
