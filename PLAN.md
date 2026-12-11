# Plan

## Phase 0: device and account (about 15 minutes)

- [x] Claim the device on trmnl.com and connect it to WiFi. Confirm it shows a native plugin, such as weather or a calendar.
- [x] Decide on **Developer edition**, which you need for API keys and private plugins, and **TRMNL+** (30 webhooks/hour, 10 KB payloads, 5-minute refreshes). Start without TRMNL+ and upgrade only if you hit the limits.
- [x] Set up the native plugins first: weather, calendar, maybe RSS. Don't rebuild what's already there.

## Phase 1: auth (about 15 minutes)

- [x] Create an account API key with `read` and `content`, and add it to `.env`.
- [x] Run `uv run scripts/trmnl.py me` and `devices`. Note the device model and its resolution.
- [x] Optional: `brew install usetrmnl/tap/trmnl` for the official CLI.

## Phase 2: hello-world webhook plugin (about 30 minutes)

> Dec. 11, 2026: the first board is now a personal one (weather, calendar, sports, LAPD helicopters). See [HANDOFF.md](HANDOFF.md) for state and next steps.

- [ ] Follow "First plugin" in the README.
- [ ] Look at it on the device. Check how small type and thin lines hold up on e-ink.
- [ ] Try the `half_horizontal` and `quadrant` layouts in a mashup to learn the space you'll have.

## Phase 3: local dev loop (about 30 minutes)

- [ ] Start Docker and install the `trmnlp` wrapper (see README).
- [ ] `trmnlp init plugins/<first-real-plugin>`, then `serve`. Iterate locally, `push` when it's ready.
- [ ] Keep each plugin in this repo under `plugins/<name>/` so markup and settings are version-controlled.

## Phase 4: first real dashboard

Pick one. Each has a recommended data strategy.

| Idea | Data | Strategy | Notes |
|---|---|---|---|
| **Bot pipeline health board** | The S3 JSON the cronbot pipelines already publish | Polling (if the files are public) or webhook from a small aggregator | Shows each bot's last-updated time with stale ones flagged. Quadrant layout, big type. Useful at a desk. |
| **Business desk econ board** | BLS/BEA/FRED latest values plus the release calendar | Webhook from a scheduled job (GitHub Actions cron) | Latest jobs, CPI, GDP numbers with "next release" dates. Fits the cronbot pattern: fetch, shape, POST under 5 KB. |
| **Climate board** | NOAA/NWS alerts, Mauna Loa CO2, daily temperature anomaly, hurricane outlooks | Polling for public feeds, webhook for derived values | A tropical-outlook quadrant in season, CO2 and anomaly the rest of the year. |
| **Morning glance (personal)** | Native weather and calendar, plus one custom quadrant | Mashup | Lowest effort. Good for learning layouts. |

**Recommended first pick: the econ board.** It reuses the bots-repo pattern (Python, uv, scheduled fetch), the data is public and small, and it gives you a webhook pipeline you can copy for the others.

### Architecture for webhook plugins

```
GitHub Actions cron (or a cronbot job)
  → fetch source data (uv run)
  → shape into merge_variables under 5 KB
  → POST to https://trmnl.com/api/custom_plugins/<uuid>
TRMNL renders the Liquid at the device's next check-in
```

- Schedule no more often than the device refreshes. Every 15 to 60 minutes is plenty, and it stays well under 12 requests an hour.
- Send the display-ready strings ("4.3%", "Dec. 17") rather than raw data, and keep the Liquid simple.
- Store the plugin UUID as a repo secret.

### Design constraints for e-ink

- This device is a **TRMNL OG (2-bit)** (`og_plus`): 800×480 with four gray levels. Black and white plus one or two grays for de-emphasis is plenty. Check how the mid-grays look on the panel before relying on them.
- Use big numbers, few elements and heavy weights. No hairlines, no thin gridlines, no color.
- Refreshes come every 15 minutes at best, so show an "as of" time on every screen.
- For charts, check the framework's Chart component first. For anything custom (D3 sparklines and the like), render server-side to a 1-bit PNG and show it as an image.

## Later

- Combine everything in one mashup playlist: econ, climate and bot health in quadrants.
- The account API (`PUT /api/plugin_settings/{id}/markup/{size}`) can deploy markup from CI. `trmnlp push --force` does the same.
- Self-hosting (Terminus, larapaper and other BYOS servers) is only worth it if you outgrow trmnl.com.