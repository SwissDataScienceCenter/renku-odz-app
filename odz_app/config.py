"""Settings, all overridable with environment variables (set them on the Renku launcher)."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _env(name: str, default: str) -> str:
    value = os.environ.get(name, "").strip()
    return value or default


@dataclass(frozen=True)
class Settings:
    ckan_api: str
    portal_url: str
    user_agent: str
    renku_url: str
    python_launcher: str
    r_launcher: str
    max_download_mb: int
    preview_rows: int
    max_features: int
    cache_ttl_s: int
    min_request_interval_s: float


def load_settings() -> Settings:
    return Settings(
        ckan_api=_env("ODZ_CKAN_API", "https://data.stadt-zuerich.ch/api/3/action"),
        portal_url=_env("ODZ_PORTAL_URL", "https://data.stadt-zuerich.ch"),
        user_agent=_env(
            "ODZ_USER_AGENT",
            "renku-odz-app/0.1 (+https://github.com/SwissDataScienceCenter/renku-odz-app)",
        ),
        renku_url=_env("ODZ_RENKU_URL", "https://renkulab.io"),
        # Full project path + launcher id of the session launchers the buttons open.
        # Defaults: the private test copy. Production: opendatazurich/starter-code.
        python_launcher=_env(
            "ODZ_PYTHON_LAUNCHER",
            "elisabet.capon/odz-starter-code-app/01M9J5DN2AC6A64CQHEJMFJGGF",
        ),
        r_launcher=_env(
            "ODZ_R_LAUNCHER",
            "elisabet.capon/odz-starter-code-app/01M9J5DN81H2Y5VQRRMCTVDE86",
        ),
        max_download_mb=int(_env("ODZ_MAX_DOWNLOAD_MB", "200")),
        preview_rows=int(_env("ODZ_PREVIEW_ROWS", "500")),
        max_features=int(_env("ODZ_MAX_FEATURES", "5000")),
        cache_ttl_s=int(_env("ODZ_CACHE_TTL_S", "3600")),
        min_request_interval_s=float(_env("ODZ_MIN_REQUEST_INTERVAL_S", "0.5")),
    )
