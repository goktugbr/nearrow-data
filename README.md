# nearrow-data

Serverless, key-free data for the Nearrow app, served by GitHub Pages at
`https://goktugbr.github.io/nearrow-data/` (branch `gh-pages`). The app only reads these files.

| Path | What | Built by | Schedule |
|---|---|---|---|
| `places/<iy>/<ix>.json`, `places/coverage.json` | OpenStreetMap places for the whole world (Geofabrik extracts) in 14 category codes, cut into 0.25° tiles | `places/tiles.py` + `.github/workflows/places.yml` in this repo | Weekly, Monday 04:00 TR time |
| `pharmacy/TR.json` | Today's and tomorrow's on-duty pharmacies in Turkey | a separate private job | Daily 07:15 and 19:30 TR time |

`publish.sh` publishes one sub-folder to `gh-pages` as a single history-less commit and keeps the
other sub-folders. It aborts if anything key-like is found in the output.

If Geofabrik refuses a runner, the failed download jobs are re-run on fresh runners by
`.github/workflows/rerun.yml` (up to 3 times). The old data stays live until every region succeeds.

## Keys
No API key or stored secret is used here. The jobs read public sources only and publish with the
temporary `GITHUB_TOKEN` that GitHub Actions creates for each run.

## License
Place data © OpenStreetMap contributors, available under the Open Database License (ODbL).
