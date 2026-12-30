# Snow wall — Timberline · Skibowl · Bachelor · Meadows

**👉 Live site: https://snow.4xavior.com/** (GitHub Pages custom domain; the old
`https://dkiiv.github.io/timberline-cams/` URL 301s here)

Single-file page (`index.html`, no build step). Four resort tabs via a button rail
right of the conditions panel; deep-linkable with `#timberline`, `#skibowl`,
`#bachelor`, `#meadows`. Default tab is Timberline.

| Resort | Cams | Conditions source | NWS gridpoint |
|---|---|---|---|
| Timberline Lodge | 8 JPEG polls (`timberlinelodge.com/snowcameras/`, ~20s cadence) + 1 TripCheck road cam (US26 at Government Camp, `pid624`, updates every few min) + timelapse buffer | scrape `timberlinelodge.com/conditions/` | PQR/142,89 |
| Mt. Hood Skibowl | 3 **provider video embeds** (Nest ×2, Verkada ×1 — no public still endpoint, so no timelapse) | JetEngine table on `skibowl.com/winter-condition-and-lift-status/` (staff-updated; WAF needs a curl-like UA) | PQR/141,88 |
| Mt. Bachelor | 9 JPEG polls from the resort's own cam API (`api.mtbachelor.com/api/v1/cams/mtn/<id>`) + 2 TripCheck road cams | daily hand-written report + sensor table (`api.mtbachelor.com/api/v1/dor/agent-friendly/snow-reports` / `/sensors`) | PDT/23,40 |
| Mt. Hood Meadows | 8 JPEG polls (wetmet.net frame.php ×7 + hdrelay snowstake snapshot) behind `skihood.com`'s webcam API | `www.skihood.com/api/weather/report` (3 elevation zones + daily bulletin; **no base depth published**) | PQR/144,88 |

Per-resort poll cadence is applied on tab switch (Timberline 20s, Meadows 60s,
Bachelor 120s; Skibowl has nothing to poll). The poll selector can override.

## Conditions & forecast panel

Refreshed every 15 min per active tab:

- **Resort report** — temp/wind headline, stat cells, open/closed status. Primary
  source is `data/conditions.json` (`{"resorts": {id: {...}}}`), served same-origin
  from Pages — no CORS, no proxy dependency. Refreshed hourly by
  `scripts/hourly_refresh.sh` on the LXC's system crontab (`13 * * * *`), which runs
  `scripts/fetch_conditions.py` (stdlib-only, four scrapers, per-resort retries and
  last-good retention) and pushes. The GitHub Action `.github/workflows/snow-report.yml`
  remains a rebase-safe backup (GitHub's schedule event never fired for this repo).
  Expect ~24 small bot commits/day; squash if it ever bothers you.
- **Fallbacks** — hourly JSON → (Timberline only) live scrape via the allorigins
  proxy → localStorage last-good → open-meteo model data (labeled "(model)").
- **Forecast** — next 5 periods from the NWS API at each resort's gridpoint
  (CORS-friendly, fetched directly).

Manual refresh of the job: `gh workflow run snow-report.yml -R dkiiv/timberline-cams`
(or Actions tab → Refresh snow report → Run workflow).

## Cam notes

- Timberline publishes still frames only (~20s server-side refresh), so its wall is
  a ~3 fps live view with a real-frame timelapse scrubber per card. Its 9th tile is
  ODOT TripCheck's US26 at Government Camp road cam (MP 54), from the same TripCheck
  index the Bachelor road cams come from; it refreshes only every few minutes, so the
  20s poll shows "no change" most ticks.
- Bachelor's cam IDs were mapped from their webcams page; id 14 is the West Village
  snow stake (identified visually from a contact sheet of the unnamed API ids).
  Ids 4/6/7/15 were lens-iced-out at capture time and are deliberately excluded.
- Meadows' wetmet snapshots refresh ~every 10 min; hdrelay serves the snowstake.
- Skibowl's three named feeds are live video players embedded as iframes — nothing
  to hash or buffer, hence no timelapse controls on those cards.
