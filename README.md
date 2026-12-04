# Hakkuuvahti

Hakkuuvahti ("clearing watch") finds large, lasting forest clearings in Finland from Sentinel-1 and Sentinel-2 satellite data and checks them against open official data. The output is a list of anomalies for a person to review and, where warranted, report to the authorities. **Tips, not evidence:** the authorities always judge legality.

**Live service: [hakkuuvahti.vercel.app](https://hakkuuvahti.vercel.app)** (alert list, map and site views; in Finnish, pilot).

It started from a case that was in the Finnish news in autumn 2026: at Google's data centre site in Muhos, a large area of forest was cleared in spring 2026 before the environmental impact assessment (YVA) was complete.

**Scope:** land-use change by large projects (forest to built land). Ordinary clear-cuts in forestry are out of scope. That keeps false alarms manageable and avoids watching private forest owners' lawful work.

## How it works

```
Sentinel-2 and Sentinel-1 time series  →  per-pixel change against a seasonal baseline
  →  clustering in time and space  →  forestry vs. land-use change
  →  cross-check against official data  →  alert levels  →  human review  →  report templates
```

- **Change detection** compares each new observation with a seasonal baseline from at least two earlier years, so a clearing in March is flagged in spring rather than the next summer. A candidate is confirmed only when most later valid observations, optical or radar, agree.
- **Alert levels** run from paper signals (official notifications of land-use change, or a project above the YVA threshold while its YVA is incomplete) to the first satellite signs and a confirmed clearing. A backtest on Muhos raised the YVA-threshold alert on 11 February 2026 from the notifications alone, two months before the satellites first saw the clearing in April.
- **Cross-checks** with open data: forest use notifications and habitats (Finnish Forest Centre), protected areas and groundwater areas (Syke), land-use plans and permits (Ryhti), species observations (laji.fi), small waters (National Land Survey, Syke), the national register of data centre projects, and the state of each project's YVA procedure. The absence of a permit in the data is never treated as proof of anything.
- **Output:** a [public alert list](https://hakkuuvahti.vercel.app) with a map, a timeline per site, imagery, and message templates with legal references for the relevant authority. Review status is kept so the same site is not alerted on every run.

## Privacy and data

Only open data and derived results are stored. Owner data is never fetched, and property identifiers are not published. Every source, its licence and its required attribution is listed in [`SOURCES.md`](SOURCES.md). Contains modified Copernicus Sentinel data.

## Stack

- **Pipeline:** Python 3.12, pystac-client, odc-stac, xarray, Dask, rioxarray, GeoPandas; Sentinel-2 from Earth Search (AWS Open Data), Sentinel-1 RTC from Microsoft Planetary Computer; OGC WFS and APIs for the official data.
- **Web:** Next.js and TypeScript on Vercel, with Postgres and Vercel Blob (`site/`).
- **Tests:** 66 pytest tests (`tests/`).

## Running it

```bash
uv sync --extra dev
uv run pytest
uv run hakkuuvahti probe            # check the data APIs and keys
uv run hakkuuvahti update muhos     # full chain for one area: ref -> fetch -> change -> alerts
uv run hakkuuvahti --help           # all commands
```

Areas are defined in `config/areas.yaml` (ETRS-TM35FIN). Some sources need API keys in `.env` (National Land Survey, laji.fi); `probe` tells which.

## How it was built

Built by one person with Claude Code agents: 70 of its 73 commits landed between 12 and 21 October 2026, including the first alerts for Muhos on day one. [`PLAN.md`](PLAN.md) records the design, a point-by-point critique of version 1, and dated decisions. It, the code comments and the CLI are in Finnish.

## Contributing

Contributions and reuse are welcome: open an issue or a pull request, in English or Finnish. That includes the whole service, not only the pipeline: improvements to the user experience of the [web service](https://hakkuuvahti.vercel.app) (the alert list, map, site views and message templates) are as welcome as code. Other ideas that would help most: more validated positive and negative cases, better cloud masking, and coverage of other kinds of large projects.

## Licence

[MIT](LICENSE). The data sources have their own licences; see [`SOURCES.md`](SOURCES.md).
