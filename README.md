# nearrow-data

Serverless data for the Nearrow app. GitHub Actions in this repo collects data and
publishes key-free files to the `gh-pages` branch, served by GitHub Pages at
`https://goktugbr.github.io/nearrow-data/`. The app only reads those files.

| File | Job | Schedule |
|---|---|---|
| `pharmacy/collect.py` | Today + tomorrow on-duty pharmacies for all 81 provinces of Turkey from e-Devlet "TİTCK Nöbetçi Eczane Sorgulama" → `pharmacy/TR.json` | Daily 07:15 and 19:30 (TR time) |
| `places/tiles.py` | Geofabrik OSM → 14 category codes → 0.25° tiles → `places/<iy>/<ix>.json` + `places/coverage.json` | Weekly, Monday 04:00 (TR time) |
| `publish.sh` | Publishes one sub-folder to `gh-pages` as a single history-less commit; aborts if anything key-like is found | after each job |

## Keys
- No API key or stored secret is used anywhere. Jobs only read public sources
  (e-Devlet, Geofabrik) and publish with the temporary `GITHUB_TOKEN` that
  GitHub Actions creates for each run and revokes afterwards.
- The Geoapify key must never be added to this repo.

## Limits
- Pages: 1 GB site, ~100 GB/month bandwidth (soft). Tiles are served gzip-compressed.
- If e-Devlet blocks GitHub's IPs the pharmacy job fails and the previous file stays online.
- If any country fails to download, that week's places publish is skipped and old data stays.
