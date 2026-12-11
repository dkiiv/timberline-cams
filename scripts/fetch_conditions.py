#!/usr/bin/env python3
"""Scrape the Timberline Lodge conditions report and write data/conditions.json.

Runs server-side in GitHub Actions (hourly) so the static page never depends on
a public CORS proxy for the resort's own numbers. Stdlib only — no deps.

Exits 0 without writing when items+status are unchanged since the last run
(keeps git history clean); exits 1 only after all retries fail, leaving the
last-good JSON untouched.
"""
import html
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

URL = "https://timberlinelodge.com/conditions/"
OUT = Path(__file__).resolve().parent.parent / "data" / "conditions.json"
UA = "Mozilla/5.0 (compatible; timberline-cams-snow-report/1.0; github-actions)"

ITEM_RE = re.compile(
    r'conditions__item-data[^>]*>(.*?)</div>\s*'
    r'<div[^>]*conditions__item-label[^>]*>(.*?)</div>',
    re.S,
)
STATUS_RE = re.compile(r'latest-updates-text-block__text[^>]*>\s*<p>(.*?)</p>', re.S)


def strip_tags(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()


def fetch() -> str:
    req = urllib.request.Request(URL, headers={"User-Agent": UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def parse(src: str) -> dict:
    items = {}
    for value, label in ITEM_RE.findall(src):
        lab = strip_tags(label)
        if lab:
            items[lab] = strip_tags(value)
    m = STATUS_RE.search(src)
    status = strip_tags(m.group(1)) if m else ""
    if not items:
        raise ValueError("no conditions__item pairs found — page structure changed?")
    return {"items": items, "status": status}


def main() -> int:
    payload = None
    last_err = None
    for attempt in range(3):
        try:
            payload = parse(fetch())
            break
        except Exception as e:  # noqa: BLE001 — retry anything transient
            last_err = e
            time.sleep(5 * (attempt + 1))
    if payload is None:
        print(f"::error::scrape failed after 3 attempts: {last_err}")
        return 1

    doc = {
        "source": URL,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **payload,
    }

    # Note: we always rewrite (fetched_at changes every run) so the page's age
    # badge reflects job liveness, not just data changes. The workflow commits
    # hourly; history noise is acceptable for a personal dashboard.
    prev_unchanged = False
    if OUT.exists():
        try:
            prev = json.loads(OUT.read_text())
            prev_unchanged = prev.get("items") == payload["items"] and prev.get("status") == payload["status"]
        except Exception:  # noqa: BLE001 — corrupt old file: overwrite
            pass

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {OUT} ({len(payload['items'])} items, data {'unchanged' if prev_unchanged else 'CHANGED'})")
    for k, v in payload["items"].items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
