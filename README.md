# Open Data Zürich catalogue app for Renku

One shared web app for every dataset on [data.stadt-zuerich.ch](https://data.stadt-zuerich.ch): search, read the metadata, preview the table, see a quick chart and a map, copy R or Python code. To work on the data, the **Open in JupyterLab** and **Open in RStudio** buttons start a personal Renku session with starter code for that file.

The app replaces the per-file session links on the portal as the first stop:

| | Before | With the app |
|---|---|---|
| A visitor clicks a dataset link | a full Renku session starts (1–2 min, a container per click) | a page in the shared app (seconds) |
| A bot follows the link | it can start an anonymous session | it loads a page; the app is `noindex, nofollow` |
| A data scientist wants to code | session | one more click: **Open in JupyterLab / RStudio** |

## Why the app isn't JupyterLab or RStudio

A Renku App is **one shared deployment for all visitors** (autoscaled 0–3 replicas, no per-user storage, no sticky routing). JupyterLab or RStudio in it would give every visitor, including anonymous ones, the same files and a shared terminal. Per-user JupyterLab and RStudio is what Renku **sessions** are for, so the app links to them.

## Architecture

```
browser ──► Shiny for Python app (Renku App, shared)
               │  odz_app/ckan.py      CKAN API: package_search (whole catalogue, cached 1 h), datastore_search
               │  odz_app/formats.py   what a resource is (CSV, Parquet, GeoJSON, GPKG, SHP, WFS, WMS…)
               │  odz_app/preview.py   bounded preview: DataStore first, file download ≤ 200 MB, geodata via WFS
               │  odz_app/snippets.py  R and Python code with a URL that really returns data
               │  odz_app/links.py     session links, deep links
               ▼
data.stadt-zuerich.ch (CKAN, DataStore, files)    www.ogd.stadt-zuerich.ch (WFS/WMS)

"Open in JupyterLab / RStudio" ──► renkulab.io/p/<ns>/<project>/sessions/<launcher>/start?PACKAGE_ID=…&RESOURCE_ID=…
```

How each kind of resource is previewed:

| Resource | Preview |
|---|---|
| CSV with the DataStore active (705 resources) | first 500 rows from `datastore_search`: no download, works for files of any size |
| Other CSV, Parquet | download up to `ODZ_MAX_DOWNLOAD_MB` (200 MB), first 500 rows |
| GPKG, SHP, GeoJSON, geo CSV | **from the dataset's WFS** (`GetCapabilities` → first layer → `GetFeature`, max 5000 features, LV95), map in WGS84 |
| WFS | as above |
| WMS | a map layer, no table |
| DXF, TIFF, PDF, ZIP, … | metadata, download link and snippet only |

Geodata goes through the WFS because the portal's geodata "download" links (`www.stadt-zuerich.ch/geodaten/download/…`) open an HTML web app, not a file.

Coordinates: Stadt Zürich publishes in **LV95 (EPSG:2056)**. The app requests LV95, reprojects to **WGS84 (EPSG:4326)** for the map only, and the snippets keep LV95 and say so.

## Run it locally

```bash
uv sync                                     # Python 3.12, versions pinned in uv.lock
.venv/bin/shiny run --port 8000 app.py      # http://localhost:8000/?dataset=geo_park
.venv/bin/python -m pytest -q
```

## Deploy as a Renku App

The project must be **public** (a Renku rule for apps).

1. In the Renku project, add a session launcher of type **App**, built from code:
   - repository: `https://github.com/SwissDataScienceCenter/renku-odz-app`
   - builder: `python`, frontend: `none` (dependencies from `pyproject.toml` + `uv.lock`; the `Procfile` starts Shiny on `$RENKU_SESSION_PORT`)
   - resource class: the smallest one (1 CPU, 4 GB is plenty)
2. Set environment variables on the launcher:

   | Variable | Value |
   |---|---|
   | `ODZ_PYTHON_LAUNCHER` | `<namespace>/<project>/<launcher id>` of the JupyterLab session launcher, e.g. `opendatazurich/starter-code/01KC1K2SN2GAQSGJ3NY602EA95` |
   | `ODZ_R_LAUNCHER` | same for RStudio, e.g. `opendatazurich/starter-code/01K7HKDF1S55RHSZPCK4SHTX1H` |
   | optional | `ODZ_MAX_DOWNLOAD_MB` (200), `ODZ_PREVIEW_ROWS` (500), `ODZ_MAX_FEATURES` (5000), `ODZ_CACHE_TTL_S` (3600), `ODZ_USER_AGENT` |

   Defaults point at a private test copy, so **set both launchers for production**.
3. Launch the app. Renku gives it its own hostname.

## The link format the portal should switch to

```
https://<app hostname>/?dataset=<dataset name>&resource=<resource id>
```

For example `https://<app hostname>/?dataset=geo_park&resource=<uuid>`. `resource` is optional. Link to the **app's own hostname**: Renku's app lobby page redirects to the bare app URL and drops query parameters.

The portal already generates its links from one template (the resource field `markdown_snippet`), so the change is one template edit on the city's side.

## Bot protection: what to do anyway

The app doesn't remove the problem by itself. On renkulab.io, a logged-out visit to a session `/start` URL **starts an anonymous session automatically** (tested 2026-12-11 on a copy of the project). Recommended, whatever happens to the app:

1. **Require login on the JupyterLab and RStudio launchers**, so anonymous visitors and bots get a login prompt instead of a session.
2. **renkulab.io `robots.txt`:** disallow `/p/*/sessions/*/start` for `User-agent: *`. Today only 5 named bots are disallowed, not Googlebot.
3. **Portal:** `rel="nofollow"` on every launch link (the app's own buttons already have it).
4. The app has `<meta name="robots" content="noindex, nofollow">`. With at most 3 replicas, it should also get a rate limit in front of it if crawler traffic grows.

## Known limits

- Previews are partial by design: 500 rows, 5000 features, files up to 200 MB. The chart uses the preview rows only.
- Geodata uses the **first** WFS layer; datasets with several layers list them in the note.
- Some WFS services fail on the city's side (one of 20 in the smoke test answered HTTP 500).
- WMS layer names are guessed from the URL; the WMS map may be empty for some services.
- The session buttons depend on the launchers' own start-up (notebook generation from `PACKAGE_ID`/`RESOURCE_ID`): unchanged from today.
- Catalogue search is a simple word match over title, name, description and tags.
- The app identifies itself to the city's servers with `renku-odz-app/0.1 (+repo URL)`. Agree this with the city; an earlier generic client got HTTP 403 from the download host.
- Cold start: an app that's been idle for 15 minutes takes a few seconds to wake up.

## Smoke test

`scripts/smoke_test.py` previews a fixed random sample of 20 real resources across formats (1 request/s). Result on 2026-12-11: **19 ok, 1 refused** (the city's WFS for `geo_abgeschlossene_tiefbauprojekte_im_oeffentlichen_grund` answered HTTP 500). Slowest preview: a Parquet file, 7.9 s.

## Licence

Apache-2.0.
