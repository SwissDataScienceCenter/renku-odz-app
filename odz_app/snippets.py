"""Copy-paste code for R and Python, per resource kind.

`data_url` is a URL that returns the data itself (for geodata: a WFS GetFeature
request), as found by the preview. Without it, the resource URL is used.
"""

from __future__ import annotations

from .formats import Kind, is_geoportal_page

_GEO = (Kind.GEOJSON, Kind.GPKG, Kind.SHP, Kind.WFS)


def _no_data_url(url: str) -> str:
    return (
        "# This link opens the city's geodata download page, not a file:\n"
        f"# {url}\n# Download the file there, then read it from disk."
    )


def python_snippet(kind: Kind, url: str, data_url: str | None = None) -> str:
    source = data_url or url
    geoportal = is_geoportal_page(url)
    if kind in _GEO or geoportal:
        if geoportal and not data_url:
            return _no_data_url(url)
        if kind is Kind.WFS and not data_url:
            return (
                "from owslib.wfs import WebFeatureService\n\n"
                f'wfs = WebFeatureService("{url.split("?")[0]}", version="1.1.0")\n'
                "list(wfs.contents)  # pick a layer, then wfs.getfeature(...)"
            )
        return (
            "import geopandas as gpd\n\n"
            f'gdf = gpd.read_file("{source}")\n'
            "print(gdf.crs)  # Stadt Zürich publishes LV95 (EPSG:2056)\n"
            "gdf.to_crs(4326).explore()  # WGS84 for web maps"
        )
    if kind is Kind.CSV:
        return f'import pandas as pd\n\ndf = pd.read_csv("{source}")\ndf.head()'
    if kind is Kind.PARQUET:
        return f'import pandas as pd\n\ndf = pd.read_parquet("{source}")\ndf.head()'
    if kind in (Kind.WMS, Kind.WMTS):
        return (
            "# A map service: no data to load, add it as a layer.\n"
            "from owslib.wms import WebMapService\n\n"
            f'wms = WebMapService("{url.split("?")[0]}", version="1.3.0")\n'
            "list(wms.contents)"
        )
    if kind is Kind.JSON:
        return f'import requests\n\ndata = requests.get("{source}", timeout=60).json()'
    return f"# Download: {url}"


def r_snippet(kind: Kind, url: str, data_url: str | None = None) -> str:
    source = data_url or url
    geoportal = is_geoportal_page(url)
    if kind in _GEO or geoportal:
        if geoportal and not data_url:
            return _no_data_url(url)
        if kind is Kind.WFS and not data_url:
            return f'library(sf)\n\nst_layers("WFS:{url.split("?")[0]}")  # pick a layer, then st_read()'
        return (
            "library(sf)\nlibrary(leaflet)\n\n"
            f'gdf <- st_read("{source}")\n'
            "st_crs(gdf)  # Stadt Zürich publishes LV95 (EPSG:2056)\n"
            "leaflet(st_transform(gdf, 4326)) |> addTiles() |> addPolygons()  # or addCircleMarkers()"
        )
    if kind is Kind.CSV:
        return f'library(readr)\n\ndf <- read_csv("{source}")\nhead(df)'
    if kind is Kind.PARQUET:
        return f'library(arrow)\n\ndf <- read_parquet("{source}")\nhead(df)'
    if kind in (Kind.WMS, Kind.WMTS):
        return (
            "library(leaflet)\n\n"
            "leaflet() |> addTiles() |>\n"
            f'  addWMSTiles("{url.split("?")[0]}", layers = "<layer>",\n'
            '              options = WMSTileOptions(format = "image/png", transparent = TRUE))'
        )
    if kind is Kind.JSON:
        return f'library(jsonlite)\n\ndata <- fromJSON("{source}")'
    return f"# Download: {url}"
