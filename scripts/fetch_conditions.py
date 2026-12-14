#!/usr/bin/env python3
"""Scrape snow conditions for four Mt. Hood / Central Oregon resorts.

Writes data/conditions.json:
    {"generated_at": ..., "resorts": {<id>: {...}}}
Each resort entry:
    {"source", "fetched_at", "temp", "temp_label", "wind", "wind_label",
     "stats": [[label, value], ...], "status"}

Sources (all verified 2026-12-14):
  timberline  timberlinelodge.com/conditions            (HTML scrape, regex)
  skibowl     skibowl.com/winter-condition-and-lift-status
              (JetEngine table; site WAF 403s python UAs and resets Chrome-UA
               connections — must present a curl-like UA)
  bachelor    api.mtbachelor.com/api/v1/dor/agent-friendly/snow-reports
              (daily hand-written report, plain text) + /sensors (markdown table)
  meadows     www.skihood.com/api/weather/report
              (JSON: three elevation zones w/ current temp+wind, daily bulletin;
               the API publishes NO base depth, so none is shown)

Runs server-side hourly (LXC cron scripts/hourly_refresh.sh, GitHub Action
backup) so the static page never needs a CORS proxy for resort numbers.
Stdlib only — no deps.

Exits 0 when at least one resort scraped fresh; a failed resort keeps its
last-good entry from the previous run instead of being dropped.
"""
import html
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "conditions.json"

URLS = {
    "timberline": "https://timberlinelodge.com/conditions/",
    "skibowl": "https://skibowl.com/winter-condition-and-lift-status/",
    "bachelor_reports": "https://api.mtbachelor.com/api/v1/dor/agent-friendly/snow-reports",
    "bachelor_sensors": "https://api.mtbachelor.com/api/v1/dor/agent-friendly/sensors",
    "meadows": "https://www.skihood.com/api/weather/report",
}
# skibowl's WAF fingerprints User-Agent strings: python-urllib gets 403 and a
# Chrome UA gets the connection reset; a curl-like UA passes.
UA = {
    "default": "Mozilla/5.0 (compatible; timberline-cams-snow-report/2.0; github-actions)",
    "skibowl": "curl/8.5.0",
}


def fetch(url: str, ua: str = "", timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": ua or UA["default"],
                                               "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def fetch_json(url: str) -> dict:
    return json.loads(fetch(url))


def strip_tags(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()


def squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- timberline
TL_ITEM_RE = re.compile(
    r'conditions__item-data[^>]*>(.*?)</div>\s*'
    r'<div[^>]*conditions__item-label[^>]*>(.*?)</div>', re.S)
TL_STATUS_RE = re.compile(r'latest-updates-text-block__text[^>]*>\s*<p>(.*?)</p>', re.S)


def wind_hph(raw: str) -> str:
    """'15NW' -> '15 mph NW' (leave anything else untouched)."""
    m = re.match(r"^([\d.]+)\s*([NSEW]+)$", raw or "")
    return f"{m.group(1)} mph {m.group(2)}" if m else (raw or "")


def scrape_timberline() -> dict:
    src = fetch(URLS["timberline"])
    items = {}
    for value, label in TL_ITEM_RE.findall(src):
        lab = strip_tags(label)
        if lab:
            items[lab] = strip_tags(value)
    if not items:
        raise ValueError("no conditions__item pairs found — page structure changed?")
    m = TL_STATUS_RE.search(src)
    status = squash(strip_tags(m.group(1))) if m else ""
    temp = items.pop("Lodge Temp", "")
    wind = items.pop("Wind (MPH)", "")
    return {"source": URLS["timberline"], "temp": temp, "temp_label": "lodge temp",
            "wind": wind_hph(wind), "wind_label": "lodge wind",
            "stats": [[k, v] for k, v in items.items()], "status": status}


# ------------------------------------------------------------------ skibowl
SB_ROW_RE = re.compile(r'jet-table__body-row[^>]*>(.*?)</tr>', re.S)
SB_CELL_RE = re.compile(r'<t[dh][^>]*>(.*?)</t[dh]>', re.S)
SB_LIFT_STATUSES = {"open", "closed", "hold", "weather hold", "maintenance"}


def scrape_skibowl() -> dict:
    src = fetch(URLS["skibowl"], ua=UA["skibowl"])
    fields, lifts = {}, []
    for row in SB_ROW_RE.findall(src):
        cells = [squash(strip_tags(c)) for c in SB_CELL_RE.findall(row)]
        cells = [c for c in cells if c]
        if not cells:
            continue
        if len(cells) >= 2 and cells[0] in ("Date", "Time", "Temperature", "Weather", "Wind",
                                            "Snow Depth", "New Snow (Last 24 Hours)",
                                            "New Snow (Last 48 Hours)", "Year to Date Snow"):
            fields[cells[0]] = cells[1]
        # lift rows carry 3-cell triples (name, status, reason), up to twice per <tr>
        for i in range(0, len(cells) - 2, 3):
            if cells[i + 1].lower() in SB_LIFT_STATUSES:
                lifts.append((cells[i], cells[i + 1], cells[i + 2]))
    if not fields:
        raise ValueError("no jet-table condition rows found — page structure changed?")
    n_open = sum(1 for _, s, _ in lifts if s.lower() == "open")
    n_closed = sum(1 for _, s, _ in lifts if s.lower() != "open")
    temp = re.sub(r"\s*degrees\s*$", "°", fields.get("Temperature", "--").strip())
    stats = [["Snow Depth", fields.get("Snow Depth", "--")],
             ["24h snow", fields.get("New Snow (Last 24 Hours)", "--")],
             ["48h snow", fields.get("New Snow (Last 48 Hours)", "--")],
             ["Year to Date", fields.get("Year to Date Snow", "--")]]
    if lifts:
        stats.append(["Lifts", f"{n_open} open / {n_closed} closed"])
    status = fields.get("Weather", "")
    if lifts and n_open == 0:
        why = next((r for _, _, r in lifts if r), "")
        status = (status + " · " if status else "") + f"All lifts closed{(' — ' + why) if why else ''}."
    return {"source": URLS["skibowl"], "temp": temp,
            "temp_label": "resort report", "wind": fields.get("Wind", "--"),
            "wind_label": "wind", "stats": stats, "status": status}


# ----------------------------------------------------------------- bachelor
BA_BASE_RE = re.compile(r"Base Depth:\s*(\d+)")
BA_TOT_RE = re.compile(r"(\d+)\s*Hour Total:\s*(\d+)\s*inch", re.I)
BA_SEASON_RE = re.compile(r"Season Total:\s*(\d+)\s*inch", re.I)
BA_NARR_RE = re.compile(r"Written Report Information:\s*(.*)$", re.S)
BA_SENSOR_RE = re.compile(r"^\|\s*([a-zA-Z]+)\s*\|\s*([\d.-]+)\s*\|\s*([A-Z]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|", re.M)


def scrape_bachelor() -> dict:
    rep = fetch(URLS["bachelor_reports"])
    sen = fetch(URLS["bachelor_sensors"])
    base = BA_BASE_RE.search(rep)
    if not base:
        raise ValueError("no 'Base Depth:' in snow report — format changed?")
    tots = {int(h): v for h, v in BA_TOT_RE.findall(rep)}
    season = BA_SEASON_RE.search(rep)
    stats = [["Base Depth", base.group(1) + "″"]]
    for h in (24, 48, 72):
        if h in tots:
            stats.append([f"{h}h snow", tots[h] + "″"])
    if season:
        stats.append(["Season Total", season.group(1) + "″"])
    # sensors: prefer the summit sensor; guard against broken anemometers
    temp, wind = "", ""
    wl = wind_label = "summit sensor"
    for name, t, direction, low, high in BA_SENSOR_RE.findall(sen):
        if name.lower() == "summit":
            temp = f"{round(float(t))}°F"
            lo, hi = float(low), float(high)
            wind = f"{lo:.0f}–{hi:.0f} mph {direction}" if hi <= 150 else f"{lo:.0f} mph {direction}"
            break
    narr = ""
    m = BA_NARR_RE.search(rep)
    if m:
        narr = squash(re.sub(r"\*+", " ", m.group(1)))[:320]
    return {"source": URLS["bachelor_reports"], "temp": temp or "--", "temp_label": wl,
            "wind": wind or "--", "wind_label": wind_label, "stats": stats,
            "status": narr or "see mtbachelor.com/the-mountain/mountain-report"}


# ------------------------------------------------------------------ meadows
MH_ZONE_SHORT = {"LOW": "Base", "INT": "Mid", "HIGH": "Summit"}
MH_DIR_MAP = {"NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W"}


def mh_dir(raw: str) -> str:
    return "".join(MH_DIR_MAP.get(p, p[:1]) for p in (raw or "").split("_"))


def scrape_meadows() -> dict:
    j = fetch_json(URLS["meadows"])
    w = (j.get("data") or {}).get("weather") or {}
    zones = w.get("weatherZones") or []
    if not zones:
        raise ValueError("no weatherZones in /api/weather/report")
    by_level = {z.get("altitudeLevel"): z for z in zones}

    def cur(z):
        infos = z.get("weatherInfos") or [{}]
        return (infos[0] or {}).get("current") or {}

    def zw(z):
        c = cur(z)
        t = (c.get("temperature") or {}).get("countryValue")
        wind = (c.get("wind") or {}).get("value") or {}
        wv = wind.get("countryValue")
        d = mh_dir((c.get("wind") or {}).get("direction") or "")
        return (f"{t}°F" if t is not None else "--",
                f"{round(float(wv))} mph {d}".strip() if wv is not None else "--")

    stats = []
    for lvl in ("LOW", "INT", "HIGH"):
        z = by_level.get(lvl)
        if not z:
            continue
        t, wv = zw(z)
        stats.append([MH_ZONE_SHORT.get(lvl, lvl), f"{t} · wind {wv}"])
    hi = by_level.get("HIGH") or zones[0]
    ht, hw = zw(hi)
    bulletin = ""
    for info in w.get("weatherSkyInfos") or []:
        if info.get("type") == "WEATHER_BULLETIN_OF_THE_DAY":
            for blk in info.get("data") or []:
                bulletin = squash(strip_tags(blk.get("data", "")))[:320]
            break
    return {"source": URLS["meadows"], "temp": ht, "temp_label": "summit · Top of Cascade Express",
            "wind": hw, "wind_label": "summit wind", "stats": stats,
            "status": bulletin or "see skihood.com/mountain-report"}


SCRAPERS = {"timberline": scrape_timberline, "skibowl": scrape_skibowl,
            "bachelor": scrape_bachelor, "meadows": scrape_meadows}


def main() -> int:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    prev = {}
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text())
            prev = old.get("resorts", old if "items" not in old else {"timberline": old})
        except Exception:  # corrupt old file: start clean
            prev = {}
    resorts, ok = {}, 0
    for rid, fn in SCRAPERS.items():
        entry = None
        for attempt in range(3):
            try:
                entry = fn()
                entry["fetched_at"] = now
                break
            except Exception as e:  # noqa: BLE001 — retry anything transient
                print(f"  {rid}: attempt {attempt + 1} failed: {e}")
                time.sleep(5 * (attempt + 1))
        if entry is None and rid in prev:
            entry = prev[rid]
            entry["stale"] = True
            print(f"  {rid}: keeping last-good from previous run")
        if entry is None:
            print(f"  {rid}: FAILED (no last-good either)")
            continue
        ok += 1 if not entry.get("stale") else 0
        resorts[rid] = entry
        print(f"  {rid}: ok ({len(entry.get('stats', []))} stats)")
    if not resorts:
        print("::error::no resort data at all — leaving file untouched")
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"generated_at": now, "resorts": resorts},
                              indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {OUT} ({ok}/4 fresh)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
