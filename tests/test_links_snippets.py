from urllib.parse import parse_qs, urlparse

from odz_app.formats import Kind
from odz_app.links import deep_link, session_url
from odz_app.snippets import python_snippet, r_snippet


def test_session_url_matches_portal_format():
    url = session_url("https://renkulab.io/", "opendatazurich/starter-code/01KC1K2SN2GAQSGJ3NY602EA95", "pkg_a", "uuid-1")
    assert url == (
        "https://renkulab.io/p/opendatazurich/starter-code/sessions/01KC1K2SN2GAQSGJ3NY602EA95/start"
        "?PACKAGE_ID=pkg_a&RESOURCE_ID=uuid-1"
    )


def test_session_url_only_passes_launcher_variables():
    # Renku rejects the whole launch on any unknown query parameter.
    query = parse_qs(urlparse(session_url("https://r", "a/b/c", "p", "r")).query)
    assert set(query) == {"PACKAGE_ID", "RESOURCE_ID"}


def test_deep_link():
    assert deep_link("https://app.example/", "pkg", "r1") == "https://app.example/?dataset=pkg&resource=r1"
    assert deep_link("https://app.example", "pkg") == "https://app.example/?dataset=pkg"


def test_snippets_use_the_right_reader():
    url = "https://example/x"
    assert "read_csv" in python_snippet(Kind.CSV, url) and "read_csv" in r_snippet(Kind.CSV, url)
    assert "read_parquet" in python_snippet(Kind.PARQUET, url) and "arrow" in r_snippet(Kind.PARQUET, url)
    assert "geopandas" in python_snippet(Kind.GPKG, url) and "st_read" in r_snippet(Kind.GPKG, url)
    assert "2056" in python_snippet(Kind.GEOJSON, url)


GEOPORTAL = "https://www.stadt-zuerich.ch/geodaten/download/Recyclinghof?format=10005"
GETFEATURE = "https://www.ogd.stadt-zuerich.ch/wfs/geoportal/Recyclinghof?SERVICE=WFS&REQUEST=GetFeature&TYPENAME=poi_x"


def test_geoportal_page_uses_the_wfs_data_url():
    for snippet in (python_snippet(Kind.GPKG, GEOPORTAL, GETFEATURE), r_snippet(Kind.GPKG, GEOPORTAL, GETFEATURE)):
        assert GETFEATURE in snippet and GEOPORTAL not in snippet


def test_geoportal_page_without_wfs_says_so():
    assert "not a file" in python_snippet(Kind.GPKG, GEOPORTAL)
    assert "not a file" in r_snippet(Kind.CSV, GEOPORTAL)


def test_wfs_without_data_url_lists_layers():
    wfs = "https://www.ogd.stadt-zuerich.ch/wfs/geoportal/Ehgraben?SERVICE=WFS&REQUEST=GetCapabilities"
    assert "wfs.contents" in python_snippet(Kind.WFS, wfs)
    assert "st_layers" in r_snippet(Kind.WFS, wfs)
