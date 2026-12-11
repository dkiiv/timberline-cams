# Timberline Lodge — live cam wall

**👉 Live site: https://dkiiv.github.io/timberline-cams/**

Single-file page. Polls the public timberlinelodge.com snowcam JPEGs (~20s cadence), buffers frames, timelapse scrubber. No build step.

The resort publishes still frames only — no HLS/RTSP/video endpoint exists publicly — so this wall is the closest thing to a live feed: ~3 fps across all 8 cams (Lodge, Pucci, Magic Mile, Jeff Flood, Palmer/Silcox, Cascades/Bruno's, Snow Stake, Summit Pass).

## Lodge conditions & forecast panel

Top of page, refreshed every 15 min:

- **Resort report** — lodge temp/wind, base depth @ 6,000′, season total, 24h/since-5am snowfall, open/closed status. Scraped client-side from `timberlinelodge.com/conditions/` via the allorigins proxy (the resort sends no CORS headers); `/get` → `/raw` fallback chain, 15s timeout, last-good result cached in localStorage.
- **Forecast** — next 5 periods from the NWS API (`api.weather.gov/gridpoints/PQR/142,89/forecast`, CORS-friendly, fetched directly).
- **Fallback** — if the resort proxy fails and nothing is cached, current temp/wind + model snow depth come from open-meteo (labeled "(model)").

