# TRMNL

Plugins, scripts and notes for a TRMNL e-ink display. Start with the setup below, then see [PLAN.md](PLAN.md) for the roadmap.

## How TRMNL works

- **The device pulls, the server never pushes.** About every 15 minutes (5 minutes at the fastest) the device calls `GET /api/display`, gets a PNG and goes back to sleep. Anything you send shows up on the *next* check-in, not right away. "Refresh now" in the web UI forces one.
- **trmnl.com renders the screen.** You write Liquid and HTML with TRMNL's CSS framework. Their server fills in your data, renders the page to an 800×480 image (1-bit on the original device, with gray-4 and gray-16 palettes available) and hands that image to the device.
- **Plugins get data in one of two ways:**
  - **Webhook:** you `POST` JSON to the plugin. Use it for data you compute on a schedule.
  - **Polling:** TRMNL `GET`s or `POST`s a URL you give it. Use it for data already published as JSON, CSV, RSS or XML.
- **Playlists rotate plugins.** Mashups put two to four plugins on one screen using the `half_horizontal`, `half_vertical` and `quadrant` layouts.

## Keys and auth

| Credential | Looks like | Where to find it | Used for |
|---|---|---|---|
| Account API key | `trmnl_…` | trmnl.com/account (needs **Developer edition**) | Account REST API: `Authorization: Bearer trmnl_…` |
| Plugin UUID | UUID | The private plugin's settings, inside its **Webhook URL** | `POST https://trmnl.com/api/custom_plugins/<uuid>` |
| Device API key | short token | Devices → Edit → Developer perks | `Access-Token` header on `/api/display`. Only needed for custom firmware or a self-hosted server |

When you create an account key, give it only the capabilities you need, probably `read` and `content`. The plugin UUID isn't technically a secret, but anyone who has it can overwrite your screen, so treat it like one.

**Warning:** don't experiment with the device API key against `/api/display`. If that endpoint gets an unknown key, the device wipes its WiFi credentials and API key.

### Local setup

Create `.env` in this folder (it's gitignored):

```sh
TRMNL_API_KEY=trmnl_...
TRMNL_PLUGIN_UUID=...             # the default plugin (hello)
TRMNL_PLUGIN_UUID_CHOPPERS=...    # one per extra plugin, chosen with --plugin choppers
# TRMNL_PAYLOAD_LIMIT=10240   # only with TRMNL+
```

Then:

```sh
uv run scripts/trmnl.py me          # confirms the key works
uv run scripts/trmnl.py devices     # lists your device(s)
```

If you'd rather not run Python, the official CLI covers the same account API: `brew install usetrmnl/tap/trmnl`. It uses browser sign-in, or reads `TRMNL_API_KEY`.

## First plugin: hello world over a webhook

1. On trmnl.com, go to **Plugins → Private Plugin → New**, choose the **Webhook** strategy and save. Copy the UUID from the end of the Webhook URL into `.env`.
2. Open **Edit Markup**, paste [plugins/hello/full.liquid](plugins/hello/full.liquid) into the Full tab and save.
3. Push some data:
   ```sh
   uv run scripts/trmnl.py push plugins/hello/payload.json --stamp
   uv run scripts/trmnl.py peek    # shows what TRMNL stored
   ```
4. Add the plugin to the device's playlist, then hit **Refresh now** or wait for the next check-in.

## Webhook limits

| | Free | TRMNL+ |
|---|---|---|
| Requests | 12/hour | 30/hour |
| Payload (`merge_variables`) | 5 KB | 10 KB |
| Fastest plugin refresh | 15 min | 5 min |

- **Merging:** each payload replaces the stored data unless you pass `merge_strategy`. `deep_merge` merges nested objects. `stream` appends to top-level arrays, capped by `stream_limit`.
- **Storing without redrawing:** add `"TRMNL_SKIP_DISPLAY": true` to the payload.
- **Skipped renders:** if the data hasn't changed, TRMNL doesn't render a new image.

## Local preview with trmnlp

`trmnlp` serves your Liquid at `http://localhost:4567` with live reload. It can also `push` and `pull` plugins to and from your account. It needs Ruby 4.0 or later, and this machine has 3.4, so use the Docker wrapper:

```sh
# Docker Desktop must be running
mkdir -p ~/.local/bin
docker run --rm --entrypoint cat trmnl/trmnlp /app/templates/init/bin/trmnlp > ~/.local/bin/trmnlp
chmod +x ~/.local/bin/trmnlp
trmnlp init plugins/<name>   # scaffolds src/full.liquid, src/settings.yml, .trmnlp.yml, …
trmnlp serve
trmnlp login                 # saves an API key to ~/.config/trmnlp/config.yml
trmnlp push
```

## References

- Developer docs: https://docs.trmnl.com/go
- Framework (CSS classes and components): https://trmnl.com/framework
- Account API (OpenAPI): https://trmnl.com/api-docs
- trmnlp: https://github.com/usetrmnl/trmnlp
- Open source plugins to borrow from: https://github.com/usetrmnl/plugins
