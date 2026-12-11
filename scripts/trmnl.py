# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx>=0.27", "python-dotenv>=1.0"]
# ///
"""Small helper for the TRMNL account API and private-plugin webhooks.

Usage:
    uv run scripts/trmnl.py me                      # check the account API key
    uv run scripts/trmnl.py devices                 # list devices
    uv run scripts/trmnl.py push payload.json       # send merge_variables to the webhook plugin
    uv run scripts/trmnl.py push payload.json --stamp
    uv run scripts/trmnl.py peek                    # show what the webhook plugin has stored
    uv run scripts/trmnl.py push plugins/choppers/payload.json --plugin choppers
    uv run scripts/trmnl.py peek --plugin choppers

Reads TRMNL_API_KEY and TRMNL_PLUGIN_UUID from .env in the project root.
With --plugin NAME, reads TRMNL_PLUGIN_UUID_NAME instead (--plugin choppers
reads TRMNL_PLUGIN_UUID_CHOPPERS). Never prints any of these values.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

BASE_URL = os.getenv("TRMNL_BASE_URL", "https://trmnl.com")
# Cloudflare blocks Python's default User-Agent on trmnl.com, so send our own.
HEADERS = {"User-Agent": "trmnl-scripts/0.1", "Accept": "application/json"}
# 5 KB on the free plan, 10 KB with TRMNL+. Set TRMNL_PAYLOAD_LIMIT=10240 if you have it.
PAYLOAD_LIMIT = int(os.getenv("TRMNL_PAYLOAD_LIMIT", "5120"))


def env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        sys.exit(f"Missing {name}. Add it to .env in the project root (see README).")
    return value


def account_get(path: str) -> dict:
    headers = {**HEADERS, "Authorization": f"Bearer {env('TRMNL_API_KEY')}"}
    r = httpx.get(f"{BASE_URL}{path}", headers=headers, timeout=20)
    if r.status_code == 401:
        sys.exit("401: the API key was rejected. Check TRMNL_API_KEY.")
    if r.status_code == 403:
        sys.exit(f"403: {r.text[:300]} (the key may be missing a capability)")
    r.raise_for_status()
    return r.json()


def webhook_url(plugin: str | None = None) -> str:
    """The default plugin's webhook, or the one named by --plugin."""
    name = "TRMNL_PLUGIN_UUID"
    if plugin:
        suffix = re.sub(r"[^A-Za-z0-9]+", "_", plugin).strip("_").upper()
        if not suffix:
            sys.exit(f"--plugin {plugin!r} has no letters or numbers to build a variable name from.")
        name = f"{name}_{suffix}"
    # Accept either the bare UUID or the whole Webhook URL pasted from the plugin page.
    uuid = env(name).rstrip("/").rsplit("/", 1)[-1]
    return f"{BASE_URL}/api/custom_plugins/{uuid}"


def ap_timestamp(dt: datetime) -> str:
    """Dec. 11, 10:42 a.m. — short AP-style stamp for the title bar."""
    months = ["Jan.", "Feb.", "March", "April", "May", "June",
              "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec."]
    hour = dt.hour % 12 or 12
    minute = "" if dt.minute == 0 else f":{dt.minute:02d}"
    meridiem = "a.m." if dt.hour < 12 else "p.m."
    return f"{months[dt.month - 1]} {dt.day}, {hour}{minute} {meridiem}"


def cmd_me(_: argparse.Namespace) -> None:
    me = account_get("/api/me")
    # /api/me echoes the full API key back; never print it.
    if isinstance(me.get("data"), dict) and me["data"].get("api_key"):
        me["data"]["api_key"] = "[hidden]"
    print(json.dumps(me, indent=2))


def cmd_devices(_: argparse.Namespace) -> None:
    print(json.dumps(account_get("/api/devices"), indent=2))


def cmd_push(args: argparse.Namespace) -> None:
    merge_variables = json.loads(Path(args.payload).read_text())
    if args.stamp:
        # Explicit zone so a CI runner (UTC) stamps the same time the device shows.
        tz = ZoneInfo(os.getenv("TRMNL_TZ", "America/Los_Angeles"))
        merge_variables["updated"] = ap_timestamp(datetime.now(tz))

    body: dict = {"merge_variables": merge_variables}
    if args.strategy:
        body["merge_strategy"] = args.strategy
    if args.stream_limit:
        body["stream_limit"] = args.stream_limit

    size = len(json.dumps(merge_variables, separators=(",", ":")).encode())
    print(f"Payload: {size:,} bytes (limit {PAYLOAD_LIMIT:,})")
    if size > PAYLOAD_LIMIT:
        sys.exit("Too large. Trim the payload or set TRMNL_PAYLOAD_LIMIT if you have TRMNL+.")
    if args.dry_run:
        print(json.dumps(body, indent=2))
        return

    r = httpx.post(webhook_url(args.plugin), headers=HEADERS, json=body, timeout=20)
    if r.status_code == 429:
        sys.exit("429: rate limited (12 requests/hour free, 30/hour TRMNL+).")
    if r.status_code >= 400:
        sys.exit(f"{r.status_code}: {r.text[:500]}")
    print(f"{r.status_code} OK. The device shows it on its next refresh.")


def cmd_peek(args: argparse.Namespace) -> None:
    r = httpx.get(webhook_url(args.plugin), headers=HEADERS, timeout=20)
    r.raise_for_status()
    print(json.dumps(r.json(), indent=2))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("me", help="GET /api/me").set_defaults(func=cmd_me)
    sub.add_parser("devices", help="GET /api/devices").set_defaults(func=cmd_devices)
    push = sub.add_parser("push", help="POST merge_variables to the webhook plugin")
    push.add_argument("payload", help="JSON file holding the merge_variables object")
    push.add_argument("--stamp", action="store_true", help="add an 'updated' timestamp")
    push.add_argument("--strategy", choices=["deep_merge", "stream"])
    push.add_argument("--stream-limit", type=int)
    push.add_argument("--dry-run", action="store_true", help="print the body and don't send it")
    push.set_defaults(func=cmd_push)
    peek = sub.add_parser("peek", help="GET the webhook plugin's stored merge_variables")
    peek.set_defaults(func=cmd_peek)
    for command in (push, peek):
        command.add_argument("--plugin", metavar="NAME",
                             help="use TRMNL_PLUGIN_UUID_<NAME> instead of TRMNL_PLUGIN_UUID")
    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
