# TRMNL personal dashboard

One 800×480 mashup keeps the agenda visible throughout the day. In the TRMNL
playlist, choose **1Lx2R** and assign these plugins.

| Position | Plugin | Contents |
| --- | --- | --- |
| Left half | Personal Calendar | Upcoming events |
| Upper right | Weather | Local forecast for today and tomorrow |
| Lower right | Sports | Last result and next game for the Dodgers and Tottenham |

Connect Calendar and Weather directly in TRMNL. Calendar events and location
settings stay out of the scheduled job. Check the mashup preview before hiding
the standalone playlist entries. The device checks in every 15 minutes.

## Sports

Create a private Webhook plugin. In Edit Markup, paste the
[quadrant](plugins/sports/quadrant.liquid) and [full](plugins/sports/full.liquid)
templates into their matching tabs. Repeat after changing either template.

Save the UUID at the end of the plugin's Webhook URL as the GitHub Actions
repository secret `TRMNL_PLUGIN_UUID_SPORTS`. The numeric settings ID is a
different value. Keep the webhook private. Anyone with it can change the screen.

The [Sports workflow](.github/workflows/sports.yml) runs at minute 11 each hour
and supports **Run workflow** for an immediate update. GitHub can delay scheduled
runs. Check the timestamp on the Sports panel for the last push.

The fetcher uses MLB Stats API and ESPN's unofficial soccer schedule.
It skips games in progress and displays times in Los Angeles time.
If either feed fails or has no usable games, the previous screen stays up.

## Local checks

Use [uv](https://docs.astral.sh/uv/) from the repository root. Fetching and
previewing the payload require no credentials.

```sh
uv run plugins/sports/fetch.py --print
uv run scripts/trmnl.py push plugins/sports/payload.json --plugin sports --stamp --dry-run
```

For a manual push, put `TRMNL_PLUGIN_UUID_SPORTS` in the ignored `.env` file.
The helper accepts the full webhook URL or the UUID. Only the optional
`me` and `devices` commands need a local `TRMNL_API_KEY`.

```sh
uv run scripts/trmnl.py push plugins/sports/payload.json --plugin sports --stamp
uv run scripts/trmnl.py peek --plugin sports
```

A successful push can take a moment to appear in stored data. The device
downloads the rendered screen separately at its next check-in.
