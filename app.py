"""Open Data Zürich catalogue: browse every dataset, preview it, then open it in JupyterLab or RStudio."""

from __future__ import annotations

import html
from urllib.parse import parse_qs

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from shiny import App, reactive, render, ui  # noqa: E402

from odz_app.ckan import CkanClient, CkanError, find_resource, search_packages  # noqa: E402
from odz_app.config import load_settings  # noqa: E402
from odz_app.formats import MAP_LAYERS, Kind, classify, size_bytes  # noqa: E402
from odz_app.links import dataset_page, session_url  # noqa: E402
from odz_app.preview import PreviewError, load_preview  # noqa: E402
from odz_app.snippets import python_snippet, r_snippet  # noqa: E402

SETTINGS = load_settings()
CLIENT = CkanClient(
    SETTINGS.ckan_api,
    SETTINGS.user_agent,
    cache_ttl_s=SETTINGS.cache_ttl_s,
    min_interval_s=SETTINGS.min_request_interval_s,
)

app_ui = ui.page_sidebar(
    ui.sidebar(
        ui.input_text("query", "Search datasets", placeholder="e.g. velo, bevölkerung, bäume"),
        ui.output_ui("dataset_picker"),
        ui.output_ui("resource_picker"),
        width=380,
    ),
    ui.tags.head(ui.tags.meta(name="robots", content="noindex, nofollow")),
    ui.output_ui("header"),
    ui.navset_card_tab(
        ui.nav_panel("Table", ui.output_ui("preview_notes"), ui.output_data_frame("table")),
        ui.nav_panel("Chart", ui.output_plot("chart", height="420px")),
        ui.nav_panel("Map", ui.output_ui("map")),
        ui.nav_panel("Code", ui.output_ui("code")),
    ),
    title="Open Data Zürich: explore and open in Renku",
    fillable=False,
)


def _size_label(resource: dict) -> str:
    size = size_bytes(resource)
    return f"{size / 1e6:.1f} MB" if size else "size unknown"


def server(input, output, session):  # noqa: A002 - Shiny's naming
    deep = reactive.value({})

    @reactive.effect
    def _read_deep_link():
        params = parse_qs((session.clientdata.url_search() or "").lstrip("?"))
        deep.set({k: v[0] for k, v in params.items() if v})

    @reactive.calc
    def packages() -> list[dict]:
        try:
            return CLIENT.all_packages()
        except (CkanError, OSError) as exc:
            ui.notification_show(f"Couldn't load the catalogue: {exc}", type="error", duration=None)
            return []

    @reactive.calc
    def matches() -> list[dict]:
        found = search_packages(packages(), input.query() or "")
        return sorted(found, key=lambda p: (p.get("title") or p["name"]).lower())

    @render.ui
    def dataset_picker():
        choices = {p["name"]: p.get("title") or p["name"] for p in matches()}
        wanted = deep.get().get("dataset")
        selected = wanted if wanted in choices else next(iter(choices), None)
        return ui.input_select(
            "dataset", f"Dataset ({len(choices)} found)", choices=choices, selected=selected, size=12
        )

    @reactive.calc
    def package() -> dict | None:
        name = input.dataset() if "dataset" in input else None
        if not name:
            return None
        return next((p for p in packages() if p["name"] == name), None)

    @render.ui
    def resource_picker():
        pkg = package()
        if not pkg:
            return None
        choices = {
            r["id"]: f"{r.get('name') or r['id']} · {classify(r).value.upper()} · {_size_label(r)}"
            for r in pkg.get("resources", [])
        }
        wanted = deep.get().get("resource")
        selected = wanted if wanted in choices else next(iter(choices), None)
        return ui.input_radio_buttons("resource", "File or service", choices=choices, selected=selected)

    @reactive.calc
    def resource() -> dict | None:
        pkg = package()
        if not pkg or "resource" not in input:
            return None
        return find_resource(pkg, input.resource())

    @reactive.calc
    def preview():
        pkg, res = package(), resource()
        if not pkg or not res:
            return None
        try:
            return load_preview(
                CLIENT, pkg, res, SETTINGS.max_download_mb, SETTINGS.preview_rows, SETTINGS.max_features
            )
        except PreviewError as exc:
            return str(exc)
        except Exception as exc:  # noqa: BLE001 - never crash the page on one bad file
            return f"Preview failed: {type(exc).__name__}: {exc}"

    @render.ui
    def header():
        pkg, res = package(), resource()
        if not pkg:
            return ui.p("Search and pick a dataset on the left.")
        buttons = []
        if res is not None:
            kind = classify(res)
            if kind not in MAP_LAYERS:
                link_attrs = {"target": "_blank", "rel": "nofollow noopener", "class": "btn btn-primary me-2"}
                buttons = [
                    ui.tags.a(
                        "Open in JupyterLab",
                        href=session_url(SETTINGS.renku_url, SETTINGS.python_launcher, pkg["name"], res["id"]),
                        **link_attrs,
                    ),
                    ui.tags.a(
                        "Open in RStudio",
                        href=session_url(SETTINGS.renku_url, SETTINGS.r_launcher, pkg["name"], res["id"]),
                        **link_attrs,
                    ),
                ]
            buttons.append(
                ui.tags.a("Download", href=res.get("url"), rel="nofollow", class_="btn btn-outline-secondary me-2")
            )
        buttons.append(
            ui.tags.a(
                "Page on the portal",
                href=dataset_page(SETTINGS.portal_url, pkg["name"]),
                target="_blank",
                class_="btn btn-outline-secondary",
            )
        )
        notes = (pkg.get("notes") or "").strip()
        return ui.div(
            ui.h3(pkg.get("title") or pkg["name"]),
            ui.p(notes[:600] + ("…" if len(notes) > 600 else "")),
            ui.p(
                ui.tags.small(
                    f"Licence: {pkg.get('license_title') or 'see portal'} · "
                    f"Updated: {(pkg.get('metadata_modified') or '')[:10]} · "
                    f"Time range: {pkg.get('timeRange') or 'n/a'}"
                )
            ),
            ui.div(*buttons, class_="mb-3"),
            ui.p(
                ui.tags.small(
                    "JupyterLab and RStudio open a personal Renku session with starter code for this file. "
                    "It takes 1 to 2 minutes to start."
                )
            ),
        )

    @render.ui
    def preview_notes():
        p = preview()
        if p is None:
            return None
        if isinstance(p, str):
            return ui.div(p, class_="alert alert-warning")
        return ui.p(ui.tags.small(" ".join(p.notes))) if p.notes else None

    @render.data_frame
    def table():
        p = preview()
        if p is None or isinstance(p, str) or p.table is None:
            return None
        return render.DataGrid(p.table, filters=True, height="520px")

    @render.plot
    def chart():
        p = preview()
        fig, ax = plt.subplots(figsize=(9, 4))
        if p is None or isinstance(p, str) or p.table is None or p.table.empty:
            ax.text(0.5, 0.5, "No data to chart", ha="center", va="center")
            ax.axis("off")
            return fig
        df = p.table
        numeric = df.select_dtypes("number").columns.tolist()
        others = [c for c in df.columns if c not in numeric]
        if not numeric:
            col = others[0]
            df[col].astype(str).value_counts().head(15).plot.barh(ax=ax)
            ax.set_title(f"Most frequent values of {col}")
        elif others:
            x, y = others[0], numeric[-1]
            df.groupby(df[x].astype(str))[y].sum().head(30).plot.bar(ax=ax)
            ax.set_title(f"{y} by {x} (preview rows only)")
        else:
            df[numeric[-1]].plot.hist(ax=ax, bins=30)
            ax.set_title(f"Distribution of {numeric[-1]} (preview rows only)")
        fig.tight_layout()
        return fig

    @render.ui
    def map():  # noqa: A001
        p, res = preview(), resource()
        if res is None:
            return None
        import folium

        kind = classify(res)
        m = folium.Map(location=[47.3769, 8.5417], zoom_start=12, tiles="CartoDB positron")
        if kind is Kind.WMS:
            ui_note = "WMS layer: the layer name is guessed from the URL."
            layer = (res.get("url") or "").split("?")[0].rstrip("/").split("/")[-1]
            folium.raster_layers.WmsTileLayer(
                url=(res.get("url") or "").split("?")[0], layers=layer, fmt="image/png", transparent=True, name=layer
            ).add_to(m)
        elif p is not None and not isinstance(p, str) and p.geo is not None and not p.geo.empty:
            ui_note = f"Source CRS: {p.source_crs}. Shown in WGS84 (EPSG:4326)."
            gdf = p.geo
            geom_types = set(gdf.geometry.geom_type)
            folium.GeoJson(gdf.to_json(), name="data").add_to(m)
            minx, miny, maxx, maxy = gdf.total_bounds
            m.fit_bounds([[miny, minx], [maxy, maxx]])
            ui_note += f" Geometry: {', '.join(sorted(geom_types))}."
        else:
            return ui.p("No map for this file.")
        srcdoc = html.escape(m.get_root().render(), quote=True)
        return ui.div(
            ui.p(ui.tags.small(ui_note)),
            ui.HTML(f'<iframe srcdoc="{srcdoc}" style="width:100%;height:560px;border:0"></iframe>'),
        )

    @render.ui
    def code():
        res = resource()
        if res is None:
            return None
        kind, url = classify(res), res.get("url") or ""
        p = preview()
        data_url = p.data_url if p is not None and not isinstance(p, str) else None
        return ui.div(
            ui.h5("Python"),
            ui.pre(python_snippet(kind, url, data_url)),
            ui.h5("R"),
            ui.pre(r_snippet(kind, url, data_url)),
        )


app = App(app_ui, server)
