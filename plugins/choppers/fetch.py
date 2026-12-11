# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx>=0.27"]
# ///
"""Find LAPD aircraft in the air and shape them into TRMNL merge_variables.

Usage:
    uv run plugins/choppers/fetch.py                  # writes plugins/choppers/payload.json
    uv run plugins/choppers/fetch.py --print          # also prints the payload
    uv run plugins/choppers/fetch.py --input saved.json   # shape a saved adsb.fi response
    uv run plugins/choppers/fetch.py --no-lookup      # skip the neighborhood lookups

Then: uv run scripts/trmnl.py push plugins/choppers/payload.json --stamp

Data: adsb.fi open data (https://opendata.adsb.fi). Personal, noncommercial use,
credited on screen, at most 1 request per second. One request per run.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
CATALOG = HERE / "lapd.csv"  # snapshot of the LAPD rows in airspace/catalogs/los-angeles.csv

# 25 nautical miles around mid-city covers all of Los Angeles.
ADSB_URL = "https://opendata.adsb.fi/api/v3/lat/34.05/lon/-118.35/dist/25"
LOOKUP_URL = "https://api.stilesdata.com/la-geography/lookup"
HEADERS = {"User-Agent": "trmnl-choppers/0.1", "Accept": "application/json"}

# The 90066 ZIP centroid, not a street address.
HOME = (34.003, -118.430)
# Catches LAPD aircraft that aren't in the catalog yet.
OWNER_PATTERN = re.compile(r"\bLAPD\b|LOS ANGELES POLICE", re.I)
# Skip aircraft whose last position is older than this, in seconds.
MAX_POSITION_AGE = 120
# The quadrant has room for about this many rows.
MAX_ROWS = 5
COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def load_catalog() -> dict[str, dict]:
    with CATALOG.open(newline="") as f:
        return {row["icao_hex"].lower(): row for row in csv.DictReader(f)}


def miles_and_direction(lat: float, lon: float) -> tuple[float, str]:
    """Great-circle miles from HOME and the compass direction to look in."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*HOME, lat, lon))
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    miles = 3958.8 * 2 * math.asin(math.sqrt(a))
    bearing = math.degrees(math.atan2(
        math.sin(dlon) * math.cos(lat2),
        math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon),
    ))
    return miles, COMPASS[round(bearing % 360 / 45) % 8]


def lookup_place(client: httpx.Client, lat: float, lon: float) -> str | None:
    """Neighborhood under the aircraft, or the city outside mapped neighborhoods."""
    try:
        r = client.get(LOOKUP_URL, params={"lat": round(lat, 4), "lon": round(lon, 4)}, timeout=10)
        r.raise_for_status()
        results = r.json().get("results") or {}
    except (httpx.HTTPError, ValueError) as e:
        print(f"Lookup failed for {lat:.4f},{lon:.4f}: {e}", file=sys.stderr)
        return None
    return results.get("neighborhood") or results.get("city")


def airborne_lapd(response: dict, catalog: dict[str, dict]) -> list[dict]:
    found = []
    for ac in response.get("ac") or []:
        hex_code = str(ac.get("hex", "")).lower()
        row = catalog.get(hex_code)
        if not row and not OWNER_PATTERN.search(str(ac.get("ownOp", ""))):
            continue
        alt = ac.get("alt_baro")
        if alt == "ground" or not isinstance(alt, (int, float)):
            continue  # parked or taxiing at Hooper Heliport, or no altitude
        lat, lon = ac.get("lat"), ac.get("lon")
        if lat is None or lon is None or ac.get("seen_pos", 0) > MAX_POSITION_AGE:
            continue
        miles, direction = miles_and_direction(lat, lon)
        found.append({
            "tail": (row or {}).get("registration") or ac.get("r") or hex_code.upper(),
            "lat": lat,
            "lon": lon,
            "alt": alt,
            "miles": miles,
            "direction": direction,
        })
    return sorted(found, key=lambda a: a["miles"])


def shape(aircraft: list[dict], places: dict[str, str | None]) -> dict:
    """Display-ready strings, so the Liquid stays simple."""
    count = len(aircraft)
    if count == 0:
        headline = "No LAPD aircraft up"
    elif count == 1:
        headline = "1 LAPD aircraft up"
    else:
        headline = f"{count} LAPD aircraft up"
    rows = []
    for a in aircraft[:MAX_ROWS]:
        miles = a["miles"]
        distance = "Under 1 mi" if miles < 1 else f"{miles:.0f} mi {a['direction']}"
        rows.append({
            "tail": a["tail"],
            "place": places.get(a["tail"]) or "Location unknown",
            # Barometric altitude above sea level, not height above the ground.
            "alt": f"{round(a['alt'] / 100) * 100:,} ft",
            "distance": distance,
        })
    payload = {"count": count, "headline": headline, "aircraft": rows, "credit": "adsb.fi"}
    if count > MAX_ROWS:
        payload["more"] = f"+{count - MAX_ROWS} more"
    return payload


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--input", help="read a saved adsb.fi response instead of fetching")
    p.add_argument("--out", default=str(HERE / "payload.json"), help="where to write the payload")
    p.add_argument("--no-lookup", action="store_true", help="skip the neighborhood lookups")
    p.add_argument("--print", action="store_true", help="print the payload too")
    args = p.parse_args()

    with httpx.Client(headers=HEADERS) as client:
        if args.input:
            response = json.loads(Path(args.input).read_text())
        else:
            r = client.get(ADSB_URL, timeout=20)
            if r.status_code == 429:
                sys.exit("429 from adsb.fi: rate limited. Wait and try again.")
            r.raise_for_status()
            response = r.json()
        if "ac" not in response:
            # Don't overwrite a good payload with "none up" when the feed is broken.
            sys.exit(f"Unexpected adsb.fi response: {str(response)[:200]}")

        aircraft = airborne_lapd(response, load_catalog())
        places = {}
        if not args.no_lookup:
            places = {a["tail"]: lookup_place(client, a["lat"], a["lon"]) for a in aircraft[:MAX_ROWS]}

    payload = shape(aircraft, places)
    text = json.dumps(payload, indent=2)
    Path(args.out).write_text(text + "\n")
    size = len(json.dumps(payload, separators=(",", ":")).encode())
    print(f"{payload['headline']}. Wrote {args.out} ({size:,} bytes).", file=sys.stderr)
    if args.print:
        print(text)


if __name__ == "__main__":
    main()
