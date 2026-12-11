import pytest

from odz_app.ckan import CkanClient, CkanError, TTLCache, find_resource, search_packages


class FakeResponse:
    def __init__(self, body, status=200):
        self._body, self.status_code = body, status

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, responses):
        self.headers = {}
        self.calls = []
        self._responses = list(responses)

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        return self._responses.pop(0)


def client(responses):
    return CkanClient("https://ckan.example/api/3/action/", "test-agent", min_interval_s=0, session=FakeSession(responses))


def test_sets_user_agent_and_url():
    c = client([FakeResponse({"success": True, "result": {"ok": 1}})])
    assert c.action("status_show") == {"ok": 1}
    assert c.session.headers["User-Agent"] == "test-agent"
    assert c.session.calls[0][0] == "https://ckan.example/api/3/action/status_show"


def test_caches_identical_calls():
    c = client([FakeResponse({"success": True, "result": {"name": "a"}})])
    assert c.package("a") == c.package("a")
    assert len(c.session.calls) == 1


def test_errors():
    with pytest.raises(CkanError, match="HTTP 500"):
        client([FakeResponse({}, status=500)]).action("x")
    with pytest.raises(CkanError, match="Not found"):
        client([FakeResponse({"success": False, "error": "Not found"})]).action("x")


def test_all_packages_pages_until_count():
    c = client(
        [
            FakeResponse({"success": True, "result": {"count": 3, "results": [{"name": "a"}, {"name": "b"}]}}),
            FakeResponse({"success": True, "result": {"count": 3, "results": [{"name": "c"}]}}),
        ]
    )
    assert [p["name"] for p in c.all_packages(page_size=2)] == ["a", "b", "c"]
    assert c.session.calls[1][1] == {"rows": 2, "start": 2}


def test_ttl_cache_expires():
    now = [0.0]
    cache = TTLCache(10, clock=lambda: now[0])
    cache.set("k", "v")
    now[0] = 5
    assert cache.get("k") == "v"
    now[0] = 11
    assert cache.get("k") is None


PKG = {"resources": [{"id": "r1"}, {"id": "r2"}]}


def test_find_resource():
    assert find_resource(PKG, "r2") == {"id": "r2"}
    assert find_resource(PKG, None) == {"id": "r1"}
    assert find_resource(PKG, "missing") is None
    assert find_resource({"resources": []}, None) is None


def test_search_packages_all_words_any_field():
    pkgs = [
        {"name": "velo_zaehlung", "title": "Velozählungen", "notes": "", "tags": [{"name": "verkehr"}]},
        {"name": "baum", "title": "Baumkataster", "notes": "Alle Bäume der Stadt", "tags": []},
    ]
    assert [p["name"] for p in search_packages(pkgs, "velo verkehr")] == ["velo_zaehlung"]
    assert [p["name"] for p in search_packages(pkgs, "BÄUME")] == ["baum"]
    assert len(search_packages(pkgs, "  ")) == 2
