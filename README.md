# Timberline Lodge — live cam wall

**👉 Live site: https://dkiiv.github.io/timberline-cams/**

Single-file page. Polls the public timberlinelodge.com snowcam JPEGs (~20s cadence), buffers frames, timelapse scrubber. No build step.

The resort publishes still frames only — no HLS/RTSP/video endpoint exists publicly — so this wall is the closest thing to a live feed: ~3 fps across all 8 cams (Lodge, Pucci, Magic Mile, Jeff Flood, Palmer/Silcox, Cascades/Bruno's, Snow Stake, Summit Pass).

## Lodge conditions & forecast panel

Top of page, refreshed every 15 min:

- **Resort report** — lodge temp/wind, base depth @ 6,000′, season total, 24h/since-5am snowfall, open/closed status. Primary source is `data/conditions.json`, served same-origin from Pages — no CORS, no proxy dependency. It's refreshed hourly by `scripts/hourly_refresh.sh` on the LXC's system crontab (`13 * * * *`), which runs `scripts/fetch_conditions.py` (stdlib-only scraper) and pushes. The GitHub Action `.github/workflows/snow-report.yml` remains as a rebase-safe backup (GitHub's schedule event never fired for this repo). Expect ~24 small bot commits/day; squash if it ever bothers you.
- **Fallbacks** — if the JSON is missing/stale/unfetchable: live scrape of `timberlinelodge.com/conditions/` via the allorigins proxy (`/get` → `/raw`, 15s timeout) → localStorage last-good → open-meteo model data (labeled "(model)").
- **Forecast** — next 5 periods from the NWS API (`api.weather.gov/gridpoints/PQR/142,89/forecast`, CORS-friendly, fetched directly).

Manual refresh of the job: `gh workflow run snow-report.yml -R dkiiv/timberline-cams` (or Actions tab → Refresh snow report → Run workflow).


