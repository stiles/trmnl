# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx>=0.27"]
# ///
"""Shape the Dodgers' and Tottenham's last result and next game into TRMNL merge_variables.

Usage:
    uv run plugins/sports/fetch.py            # writes plugins/sports/payload.json
    uv run plugins/sports/fetch.py --print    # also prints the payload

Then: uv run scripts/trmnl.py push plugins/sports/payload.json --stamp --plugin sports

Dodgers: the MLB Stats API. Tottenham: ESPN's site API, which is undocumented and
can change without notice. If either source fails, nothing is written, so the
last good screen stays up.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

HERE = Path(__file__).resolve().parent
HEADERS = {"User-Agent": "trmnl-sports/0.1", "Accept": "application/json"}
TZ = ZoneInfo(os.getenv("TRMNL_TZ", "America/Los_Angeles"))

MLB_URL = "https://statsapi.mlb.com/api/v1/schedule"
DODGERS_ID = 119
# The `all` path covers the league and the cups. `eng.1` would be Premier League only.
ESPN_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/367/schedule"
SPURS_ID = "367"

MONTHS = ["Jan.", "Feb.", "March", "April", "May", "June",
          "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec."]
COMPETITIONS = {
    "English Premier League": "Premier League",
    "English FA Cup": "FA Cup",
    "English Carabao Cup": "Carabao Cup",
    "English League Cup": "League Cup",
    "Club Friendly": "Friendly",
    "UEFA Champions League": "Champions League",
    "UEFA Europa League": "Europa League",
    "UEFA Conference League": "Conference League",
}


def ap_date(d: date, today: date) -> str:
    if d == today:
        return "Today"
    if d == today + timedelta(days=1):
        return "Tomorrow"
    if d == today - timedelta(days=1):
        return "Yesterday"
    text = f"{MONTHS[d.month - 1]} {d.day}"
    # Offseason gaps can cross a year boundary in either direction.
    return text if abs((d - today).days) < 300 else f"{text}, {d.year}"


def ap_time(dt: datetime) -> str:
    if dt.minute == 0 and dt.hour in (0, 12):
        return "noon" if dt.hour == 12 else "midnight"
    minute = "" if dt.minute == 0 else f":{dt.minute:02d}"
    return f"{dt.hour % 12 or 12}{minute} {'a.m.' if dt.hour < 12 else 'p.m.'}"


def local(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(TZ)


def score_line(us: str, our_score: int, them: str, their_score: int) -> tuple[str, str]:
    """('W', 'Dodgers 5, Giants 2'): result letter and an AP-style score, winner first."""
    if our_score > their_score:
        return "W", f"{us} {our_score}, {them} {their_score}"
    if our_score < their_score:
        return "L", f"{them} {their_score}, {us} {our_score}"
    return "D", f"{us} {our_score}, {them} {their_score}"


def get(client: httpx.Client, url: str, params: dict | None = None) -> dict:
    r = client.get(url, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


# ---------- Dodgers ----------

def dodgers(client: httpx.Client, now: datetime) -> dict:
    today = now.date()
    data = get(client, MLB_URL, {
        "sportId": 1,
        "teamId": DODGERS_ID,
        "startDate": (today - timedelta(days=200)).isoformat(),
        "endDate": (today + timedelta(days=150)).isoformat(),
        "gameType": "S,R,F,D,L,W",
        "hydrate": "team",
    })
    games = [g for day in data["dates"] for g in day.get("games", [])]
    games.sort(key=lambda g: g["gameDate"])

    def sides(g: dict) -> tuple[dict, dict, bool]:
        home, away = g["teams"]["home"], g["teams"]["away"]
        at_home = home["team"]["id"] == DODGERS_ID
        return (home, away, True) if at_home else (away, home, False)

    def note(g: dict) -> str:
        if g["gameType"] == "S":
            return "Spring training"
        if g["gameType"] == "R":
            return ""
        text = g.get("description") or g.get("seriesDescription") or ""
        text = re.sub(r" '[A-Z]'", "", text)  # "NLDS 'B' Game 1" -> "NLDS Game 1"
        return f"{text}, if necessary" if g.get("ifNecessary") == "Y" else text

    # Postponed and canceled games also report an abstract state of "Final", so require a score.
    played = [g for g in games
              if g["status"]["abstractGameState"] == "Final"
              and g["status"]["detailedState"] in ("Final", "Completed Early", "Game Over")
              and g["teams"]["home"].get("score") is not None]
    upcoming = [g for g in games
                if g["status"]["abstractGameState"] == "Preview"
                and g["status"]["detailedState"] not in ("Postponed", "Cancelled")
                and local(g["gameDate"]).date() >= today]

    out: dict = {"name": "Dodgers", "last": None, "next": None}
    if played:
        g = played[-1]
        us, them, _ = sides(g)
        result, score = score_line("Dodgers", us["score"], them["team"]["teamName"], them["score"])
        if result == "D":
            result = "T"  # spring training games can end tied
        out["last"] = {
            "result": result,
            "score": score,
            "when": ap_date(date.fromisoformat(g["officialDate"]), today),
            "note": note(g),
        }
    if upcoming:
        g = upcoming[0]
        _, them, at_home = sides(g)
        start = local(g["gameDate"])
        when = ap_date(start.date(), today)
        if not g["status"].get("startTimeTBD"):
            when = f"{when}, {ap_time(start)}"
        out["next"] = {
            "match": f"{'vs.' if at_home else 'at'} {them['team']['teamName']}",
            "when": when,
            "note": note(g),
        }
    if not (out["last"] or out["next"]):
        raise ValueError("No results or scheduled games")
    return out


# ---------- Tottenham ----------

def tottenham(client: httpx.Client, now: datetime) -> dict:
    today = now.date()
    results = get(client, ESPN_URL)["events"]
    fixtures = get(client, ESPN_URL, {"fixture": "true"})["events"]
    events = {e["id"]: e for e in fixtures + results}.values()

    def parts(e: dict) -> tuple[dict, dict, dict, bool]:
        comp = e["competitions"][0]
        us = next(c for c in comp["competitors"] if c["team"]["id"] == SPURS_ID)
        them = next(c for c in comp["competitors"] if c["team"]["id"] != SPURS_ID)
        return comp, us, them, us["homeAway"] == "home"

    def goals(c: dict) -> int:
        s = c.get("score")
        return int(float(s["value"] if isinstance(s, dict) else s))

    def name(c: dict) -> str:
        return c["team"].get("shortDisplayName") or c["team"]["displayName"]

    def competition(e: dict) -> str:
        league = (e.get("league") or {}).get("name", "")
        return COMPETITIONS.get(league, league.removeprefix("English "))

    def state(e: dict) -> dict:
        return e["competitions"][0]["status"]["type"]

    ordered = sorted(events, key=lambda e: e["date"])
    played = [e for e in ordered if state(e).get("state") == "post" and state(e).get("completed")]
    upcoming = [e for e in ordered
                if state(e).get("state") == "pre"
                and state(e).get("name") == "STATUS_SCHEDULED"
                and local(e["date"]).date() >= today]

    out: dict = {"name": "Tottenham", "last": None, "next": None}
    if played:
        e = played[-1]
        _, us, them, _ = parts(e)
        result, score = score_line("Tottenham", goals(us), name(them), goals(them))
        out["last"] = {
            "result": result,
            "score": score,
            "when": ap_date(local(e["date"]).date(), today),
            "note": competition(e),
        }
    if upcoming:
        e = upcoming[0]
        _, _, them, at_home = parts(e)
        start = local(e["date"])
        when = ap_date(start.date(), today)
        if e.get("timeValid", True):
            when = f"{when}, {ap_time(start)}"
        out["next"] = {
            "match": f"{'vs.' if at_home else 'at'} {name(them)}",
            "when": when,
            "note": competition(e),
        }
    if not (out["last"] or out["next"]):
        raise ValueError("No results or scheduled games")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=str(HERE / "payload.json"), help="where to write the payload")
    p.add_argument("--print", action="store_true", help="print the payload too")
    args = p.parse_args()

    now = datetime.now(TZ)
    teams = []
    with httpx.Client(headers=HEADERS) as client:
        for label, fetch in (("Dodgers", dodgers), ("Tottenham", tottenham)):
            try:
                teams.append(fetch(client, now))
            except (httpx.HTTPError, KeyError, ValueError, TypeError, StopIteration) as e:
                # A partial payload would blank the other team's half of the screen.
                sys.exit(f"{label} fetch failed, nothing written: {type(e).__name__}: {e}")

    payload = {"teams": teams}
    text = json.dumps(payload, indent=2)
    Path(args.out).write_text(text + "\n")
    size = len(json.dumps(payload, separators=(",", ":")).encode())
    print(f"Wrote {args.out} ({size:,} bytes).", file=sys.stderr)
    if args.print:
        print(text)


if __name__ == "__main__":
    main()
