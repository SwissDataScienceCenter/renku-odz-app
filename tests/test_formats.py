import pytest

from odz_app.formats import Kind, classify, is_geoportal_page, size_bytes, wfs_layer_name

GEO = "https://www.stadt-zuerich.ch/geodaten/download/Kreisbuero"
WFS = "https://www.ogd.stadt-zuerich.ch/wfs/geoportal/Ehgraben?SERVICE=WFS&REQUEST=GetCapabilities&VERSION=1.1.0"
WMS = "https://www.ogd.stadt-zuerich.ch/wms/geoportal/Ehgraben?SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0"


@pytest.mark.parametrize(
    ("resource", "kind"),
    [
        ({"format": "CSV", "url": "https://data.stadt-zuerich.ch/dataset/x/download/a.csv"}, Kind.CSV),
        ({"format": "parquet", "url": "https://data.stadt-zuerich.ch/dataset/x/download/a.parquet"}, Kind.PARQUET),
        ({"format": "gpkg", "url": f"{GEO}?format=10005"}, Kind.GPKG),
        ({"format": "SHP", "url": f"{GEO}?format=10007"}, Kind.SHP),
        # Stadt Zürich labels GeoJSON downloads as JSON.
        ({"format": "JSON", "url": f"{GEO}?format=geojson_link"}, Kind.GEOJSON),
        ({"format": "WFS", "url": WFS}, Kind.WFS),
        ({"format": "WMS", "url": WMS}, Kind.WMS),
        # Service detected from the URL even with a wrong format label.
        ({"format": "API", "url": WFS}, Kind.WFS),
        ({"format": "", "url": "https://x/y/data.csv"}, Kind.CSV),
        ({"format": "", "url": "https://x/y/data", "mimetype": "text/csv"}, Kind.CSV),
        ({"format": "dxf", "url": "https://x/y/plan.dxf"}, Kind.OTHER),
        ({"format": "JSON", "url": "https://x/api/data.json"}, Kind.JSON),
        ({}, Kind.OTHER),
    ],
)
def test_classify(resource, kind):
    assert classify(resource) is kind


@pytest.mark.parametrize(("value", "expected"), [("3078119", 3078119), (42, 42), (None, None), ("", None), ("0", None)])
def test_size_bytes(value, expected):
    assert size_bytes({"size": value}) == expected


def test_wfs_layer_name():
    assert wfs_layer_name(WFS) == "Ehgraben"
    assert wfs_layer_name("https://data.stadt-zuerich.ch/dataset/x") is None


def test_is_geoportal_page():
    assert is_geoportal_page(f"{GEO}?format=10005")
    assert not is_geoportal_page(WFS)
    assert not is_geoportal_page("https://data.stadt-zuerich.ch/dataset/x/download/a.csv")
