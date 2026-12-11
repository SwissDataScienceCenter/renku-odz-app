"""Load a bounded preview of a resource: a table or a GeoDataFrame in WGS84."""

from __future__ import annotations

import io
from dataclasses import dataclass, field

import pandas as pd
import requests

from .ckan import CkanClient
import xml.etree.ElementTree as ET

from .formats import GEO_FILES, TABULAR, Kind, classify, is_geoportal_page, size_bytes


class PreviewError(RuntimeError):
    pass


@dataclass
class Preview:
    kind: Kind
    table: pd.DataFrame | None = None
    geo: object | None = None  # geopandas.GeoDataFrame in EPSG:4326
    source_crs: str | None = None
    data_url: str | None = None  # a URL that returns the data itself, for the code snippets
    notes: list[str] = field(default_factory=list)


def _download(session: requests.Session, url: str, max_bytes: int, timeout_s: float = 60) -> bytes:
    with session.get(url, stream=True, timeout=timeout_s, allow_redirects=True) as resp:
        if resp.status_code == 403:
            raise PreviewError(
                "The data server refused the download (HTTP 403). Use the download link or a session."
            )
        if resp.status_code >= 400:
            raise PreviewError(f"Download failed: HTTP {resp.status_code}")
        length = resp.headers.get("Content-Length")
        if length and int(length) > max_bytes:
            raise PreviewError(f"File too large to preview ({int(length) / 1e6:.0f} MB).")
        chunks, total = [], 0
        for chunk in resp.iter_content(chunk_size=1 << 16):
            total += len(chunk)
            if total > max_bytes:
                raise PreviewError(f"File too large to preview (over {max_bytes / 1e6:.0f} MB).")
            chunks.append(chunk)
    return b"".join(chunks)


def _table_from_datastore(client: CkanClient, resource_id: str, rows: int) -> pd.DataFrame:
    result = client.datastore_rows(resource_id, rows)
    df = pd.DataFrame.from_records(result.get("records", []))
    return df.drop(columns=["_id"], errors="ignore")


def _to_wgs84(gdf):
    source = gdf.crs.to_string() if gdf.crs is not None else None
    if gdf.crs is None:
        # Stadt Zürich publishes LV95 unless stated otherwise; coordinates > 1e6 are LV95.
        bounds = gdf.total_bounds
        gdf = gdf.set_crs(2056 if bounds[0] > 1_000_000 else 4326, allow_override=True)
        source = f"{gdf.crs.to_string()} (assumed)"
    return gdf.to_crs(4326), source


GEOJSON_FORMAT = "application/vnd.geo+json"


def wfs_feature_types(client: CkanClient, wfs_url: str) -> list[str]:
    """Feature type names from GetCapabilities (cached)."""
    base = wfs_url.split("?")[0]
    key = ("wfs-capabilities", base)
    cached = client.cache.get(key)
    if cached is not None:
        return cached
    caps = _download(client.session, f"{base}?SERVICE=WFS&REQUEST=GetCapabilities&VERSION=1.1.0", 20_000_000)
    root = ET.fromstring(caps)
    names = [
        el.text.strip()
        for ft in root.iter()
        if ft.tag.endswith("FeatureType")
        for el in ft
        if el.tag.endswith("Name") and el.text
    ]
    if not names:
        raise PreviewError("The WFS service lists no feature types.")
    client.cache.set(key, names)
    return names


def wfs_getfeature_url(wfs_url: str, type_name: str, max_features: int | None = None) -> str:
    # WFS 1.1.0 in LV95: avoids the EPSG:4326 axis-order trap; the app reprojects itself.
    url = (
        f"{wfs_url.split('?')[0]}?SERVICE=WFS&VERSION=1.1.0&REQUEST=GetFeature&TYPENAME={type_name}"
        f"&OUTPUTFORMAT={GEOJSON_FORMAT}&SRSNAME=EPSG:2056"
    )
    return f"{url}&MAXFEATURES={max_features}" if max_features else url


def load_preview(
    client: CkanClient,
    package: dict,
    resource: dict,
    max_download_mb: int,
    preview_rows: int,
    max_features: int,
) -> Preview:
    kind = classify(resource)
    preview = Preview(kind=kind)
    url = resource.get("url") or ""
    max_bytes = max_download_mb * 1_000_000
    size = size_bytes(resource)

    if kind in TABULAR and not is_geoportal_page(url):
        preview.data_url = url
        if resource.get("datastore_active") in (True, "true", "True"):
            preview.table = _table_from_datastore(client, resource["id"], preview_rows)
            preview.notes.append(f"First {len(preview.table)} rows, from the portal's DataStore.")
            return preview
        if size and size > max_bytes:
            raise PreviewError(
                f"File too large to preview ({size / 1e6:.0f} MB). Use the code snippet or a session."
            )
        data = _download(client.session, url, max_bytes)
        preview.data_url = url
        if kind is Kind.CSV:
            preview.table = pd.read_csv(io.BytesIO(data), nrows=preview_rows, sep=None, engine="python")
        else:
            preview.table = pd.read_parquet(io.BytesIO(data)).head(preview_rows)
        preview.notes.append(f"First {len(preview.table)} rows of the file.")
        return preview

    geoportal = is_geoportal_page(url)
    if kind in GEO_FILES or geoportal:
        import geopandas as gpd

        wfs = resource if kind is Kind.WFS else next(
            (r for r in package.get("resources", []) if classify(r) is Kind.WFS), None
        )
        if wfs is not None:
            type_names = wfs_feature_types(client, wfs["url"])
            type_name = type_names[0]
            preview.data_url = wfs_getfeature_url(wfs["url"], type_name)
            data = _download(client.session, wfs_getfeature_url(wfs["url"], type_name, max_features), max_bytes)
            note = f"From the dataset's WFS service, layer {type_name}"
            if len(type_names) > 1:
                note += f" (1 of {len(type_names)}: {', '.join(type_names)})"
            preview.notes.append(note + ".")
        elif geoportal:
            raise PreviewError(
                "This link opens the city's geodata download page, not a file, and the dataset has no WFS service. "
                "Download it from the page."
            )
        else:
            data = _download(client.session, url, max_bytes)
            preview.data_url = url
        try:
            gdf = gpd.read_file(io.BytesIO(data))
        except Exception as exc:  # noqa: BLE001 - many GDAL error types
            raise PreviewError(f"Couldn't read the geodata: {exc}") from exc
        if gdf.crs is None and wfs is not None:
            gdf = gdf.set_crs(2056)
        if len(gdf) >= max_features:
            preview.notes.append(f"Showing the first {max_features} features.")
        preview.geo, preview.source_crs = _to_wgs84(gdf)
        preview.table = pd.DataFrame(preview.geo.drop(columns="geometry")).head(preview_rows)
        return preview

    if kind in (Kind.WMS, Kind.WMTS):
        preview.notes.append("A map service: open it in a GIS or use the code snippet. No table to preview.")
        return preview

    preview.notes.append("No preview for this format. Use the download link.")
    return preview
