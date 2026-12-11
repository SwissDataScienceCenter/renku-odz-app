"""Decide what kind of resource we have, from CKAN's format field, URL and mimetype."""

from __future__ import annotations

from enum import Enum
from urllib.parse import parse_qs, urlparse


class Kind(str, Enum):
    CSV = "csv"
    PARQUET = "parquet"
    GEOJSON = "geojson"
    GPKG = "gpkg"
    SHP = "shp"
    WFS = "wfs"
    WMS = "wms"
    WMTS = "wmts"
    JSON = "json"
    OTHER = "other"


TABULAR = {Kind.CSV, Kind.PARQUET}
GEO_FILES = {Kind.GEOJSON, Kind.GPKG, Kind.SHP, Kind.WFS}
MAP_LAYERS = {Kind.WMS, Kind.WMTS}

_FORMAT_MAP = {
    "csv": Kind.CSV,
    "parquet": Kind.PARQUET,
    "geojson": Kind.GEOJSON,
    "gpkg": Kind.GPKG,
    "geopackage": Kind.GPKG,
    "shp": Kind.SHP,
    "shapefile": Kind.SHP,
    "wfs": Kind.WFS,
    "wms": Kind.WMS,
    "wmts": Kind.WMTS,
    "json": Kind.JSON,
}


def classify(resource: dict) -> Kind:
    fmt = (resource.get("format") or "").strip().lower()
    url = resource.get("url") or ""
    parsed = urlparse(url)
    path = parsed.path.lower()
    query = {k.lower(): [v.lower() for v in vs] for k, vs in parse_qs(parsed.query).items()}

    # Stadt Zürich geodata downloads: .../geodaten/download/<Name>?format=geojson_link
    if "geojson" in " ".join(query.get("format", [])):
        return Kind.GEOJSON
    service = " ".join(query.get("service", []))
    if service in ("wfs", "wms", "wmts"):
        return Kind(service)

    if fmt in _FORMAT_MAP:
        kind = _FORMAT_MAP[fmt]
        # A JSON resource that is really GeoJSON.
        if kind is Kind.JSON and (path.endswith(".geojson") or "geojson" in path):
            return Kind.GEOJSON
        return kind

    for suffix, kind in ((".csv", Kind.CSV), (".parquet", Kind.PARQUET), (".geojson", Kind.GEOJSON), (".gpkg", Kind.GPKG)):
        if path.endswith(suffix):
            return kind
    if (resource.get("mimetype") or "") == "text/csv":
        return Kind.CSV
    return Kind.OTHER


def size_bytes(resource: dict) -> int | None:
    try:
        size = int(resource.get("size"))
    except (TypeError, ValueError):
        return None
    return size if size > 0 else None


def is_geoportal_page(url: str) -> bool:
    """Stadt Zürich geodata "download" links open an HTML web app, not a file."""
    parsed = urlparse(url or "")
    return parsed.netloc.endswith("stadt-zuerich.ch") and parsed.path.startswith("/geodaten/download")


def wfs_layer_name(url: str) -> str | None:
    """https://www.ogd.stadt-zuerich.ch/wfs/geoportal/<Layer>?SERVICE=WFS... -> <Layer>"""
    parts = [p for p in urlparse(url).path.split("/") if p]
    if len(parts) >= 3 and parts[0].lower() == "wfs":
        return parts[-1]
    return None
