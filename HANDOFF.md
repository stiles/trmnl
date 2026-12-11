# Handoff: personal home board (Dec. 11, 2026)

Development paused here, to resume on a personal computer. This folder is not a git repo yet. Copy it over without `.env`, and create a fresh `.env` there (see README).

## Done

- Device claimed. Developer edition active. Account API key created, then rotated after the first one leaked into a log (`examples/test_output_log.txt`, now redacted).
- `scripts/trmnl.py me` and `devices` work. `me` now hides the `api_key` field that `/api/me` echoes back.
- Device: TRMNL OG (2-bit), model `og_plus`, 800×480, four grays, firmware 1.8.16, 15-minute refresh, weak Wi-Fi (30%, RSSI -73). Account time zone: America/Los_Angeles.
- `--stamp` uses `TRMNL_TZ`, which defaults to America/Los_Angeles, so CI runners on UTC stamp local time.

## Decided: the first board is personal, not the econ board

Four quadrants in one mashup:

| Quadrant | Approach | Code needed |
|---|---|---|
| Weather, ZIP 90066 | Native TRMNL weather plugin | None |
| Family Google Calendar | Native TRMNL Google Calendar plugin. Sign in on trmnl.com so calendar data never touches this repo | None |
| Sports: Dodgers and Tottenham, last result and next game | Webhook plugin fed by a scheduled script | Yes |
| LAPD helicopters in the air | Webhook plugin fed by a scheduled script | Yes |

Set up the two native plugins first and check how they look at quadrant size (400×240) before building the custom ones.

## Data sources (tested live on Dec. 11, 2026)

**Dodgers: MLB Stats API.** No key needed. The same source as the `dodgers` repo.
- `GET https://statsapi.mlb.com/api/v1/schedule?sportId=1&teamId=119&startDate=<today-200d>&endDate=<today+150d>&gameType=S,R,F,D,L,W&hydrate=team,linescore`
- Last game = the latest with `status.abstractGameState == "Final"`. Next game = the first that isn't final.
- As of today: the last game was NLCS Game 6 (or the last of the series), Brewers 6, Dodgers 4, on Oct. 15 local time. The next is spring training vs. the White Sox on Feb. 19, 2027. Handle the offseason gap ("Next: spring training, Feb. 19").

**Tottenham: ESPN's undocumented site API.** No key needed, but the API isn't official, so it could change without notice.
- Results: `GET https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/367/schedule`
- Fixtures: the same URL with `?fixture=true`. The `all` path includes cups. `eng.1` is Premier League only.
- As of today: the last match was Tottenham 1, Arsenal 1 (Dec. 6). The next is listed as Hull City v Tottenham, Dec. 14, under "Premier League". Double-check that against another source before trusting the feed.
- The `english-football-leagues` repo scrapes fbref, which is a heavier fallback.

**LAPD helicopters: adsb.fi open data.** The same provider as `airspace`. Personal, noncommercial use only, with credit to adsb.fi. Limit is 1 request per second.
- `GET https://opendata.adsb.fi/api/v3/lat/34.05/lon/-118.35/dist/25` covers the whole city. The test response was 71 KB with 128 aircraft, and N472LA (`ownOp` "LAPD AIR SUPPORT DIVISION") was up at 1,250 ft.
- Match on the LAPD hex codes in `~/github/airspace/catalogs/los-angeles.csv`. Copy a snapshot of those rows into this repo rather than reading across repos. Fall back to `ownOp` matching `\bLAPD\b|LOS ANGELES POLICE`, the pattern from `airspace/catalogs/operators.csv`.
- Drop aircraft with `alt_baro == "ground"` (parked at Hooper Heliport).
- Optional: label the neighborhood under each helicopter with `https://api.stilesdata.com/la-geography/lookup?lat=..&lon=..`. Show the distance from the 90066 ZIP centroid (about 34.003, -118.430) rather than a real home address.
- Later: circling or hovering detection like airspace's `behaviors.py`. That needs position history, so it's out of scope for v1.

## Next steps

1. Native weather (90066) and Google Calendar plugins. Build a mashup and look at quadrant sizes on the device.
2. `plugins/choppers/`: a fetch script that shapes the data into `merge_variables` well under 5 KB (for example `{count, updated, aircraft: [{tail, neighborhood, alt_ft, mi_from_home}]}`), plus `quadrant.liquid` and `full.liquid`. Push with `scripts/trmnl.py push`.
3. `plugins/sports/`: the same pattern, as `{dodgers: {last, next}, spurs: {last, next}, updated}` with display-ready strings.
4. Scheduling: GitHub Actions cron (choppers every 15 minutes, sports hourly), or a Raspberry Pi if one is already running airspace. Each webhook plugin gets 12 requests an hour on the free plan.
5. Install trmnlp through Docker for local previews (see README).

## Open questions

- Does the Hull City fixture hold up against another source?
- Should the helicopter quadrant include LASD, CHP and LA County Fire? They're all in the airspace catalog. The test caught several county aircraft up at the same time.
- Do the native plugins look good at quadrant size, or would one custom full-screen board read better?
