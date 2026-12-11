"""A small, polite CKAN client: one shared HTTP session, a TTL cache and a minimum interval between requests."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

import requests


class CkanError(RuntimeError):
    pass


class TTLCache:
    def __init__(self, ttl_s: int, clock: Callable[[], float] = time.monotonic):
        self.ttl_s = ttl_s
        self._clock = clock
        self._data: dict[Any, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: Any) -> Any | None:
        with self._lock:
            hit = self._data.get(key)
            if hit is None:
                return None
            stored_at, value = hit
            if self._clock() - stored_at > self.ttl_s:
                del self._data[key]
                return None
            return value

    def set(self, key: Any, value: Any) -> None:
        with self._lock:
            self._data[key] = (self._clock(), value)


class CkanClient:
    def __init__(
        self,
        api_base: str,
        user_agent: str,
        cache_ttl_s: int = 3600,
        min_interval_s: float = 0.5,
        session: requests.Session | None = None,
        timeout_s: float = 30,
    ):
        self.api_base = api_base.rstrip("/")
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = user_agent
        self.cache = TTLCache(cache_ttl_s)
        self.min_interval_s = min_interval_s
        self.timeout_s = timeout_s
        self._last_request = 0.0
        self._throttle_lock = threading.Lock()

    def _throttle(self) -> None:
        with self._throttle_lock:
            wait = self.min_interval_s - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.monotonic()

    def action(self, name: str, **params: Any) -> Any:
        key = (name, tuple(sorted(params.items())))
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        self._throttle()
        resp = self.session.get(f"{self.api_base}/{name}", params=params, timeout=self.timeout_s)
        if resp.status_code >= 400:
            raise CkanError(f"CKAN {name} failed: HTTP {resp.status_code}")
        body = resp.json()
        if not body.get("success"):
            raise CkanError(f"CKAN {name} failed: {body.get('error')}")
        result = body["result"]
        self.cache.set(key, result)
        return result

    def all_packages(self, page_size: int = 1000) -> list[dict]:
        """Every dataset, with resources, in as few requests as possible."""
        packages: list[dict] = []
        start = 0
        while True:
            result = self.action("package_search", rows=page_size, start=start)
            batch = result.get("results", [])
            packages.extend(batch)
            start += len(batch)
            if not batch or start >= result.get("count", 0):
                return packages

    def package(self, name_or_id: str) -> dict:
        return self.action("package_show", id=name_or_id)

    def datastore_rows(self, resource_id: str, limit: int) -> dict:
        return self.action("datastore_search", resource_id=resource_id, limit=limit)


def find_resource(package: dict, resource_id: str | None) -> dict | None:
    resources = package.get("resources", [])
    if not resources:
        return None
    if resource_id:
        for res in resources:
            if res.get("id") == resource_id:
                return res
        return None
    return resources[0]


def search_packages(packages: list[dict], query: str) -> list[dict]:
    """Case-insensitive match on all words, in title, name, description and tags."""
    words = [w for w in query.lower().split() if w]
    if not words:
        return packages

    def haystack(p: dict) -> str:
        tags = " ".join(t.get("name", "") for t in p.get("tags", []))
        return " ".join([p.get("title") or "", p.get("name") or "", p.get("notes") or "", tags]).lower()

    return [p for p in packages if all(w in haystack(p) for w in words)]
