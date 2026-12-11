"""Preview a mixed sample of real resources and report what breaks.

Usage: python scripts/smoke_test.py [package_search.json]
With a cached package_search response, the catalogue isn't fetched again.
Requests are spaced by ODZ_MIN_REQUEST_INTERVAL_S (default 1 s here).
"""

from __future__ import annotations

import json
import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("ODZ_MIN_REQUEST_INTERVAL_S", "1")

from odz_app.ckan import CkanClient  # noqa: E402
from odz_app.config import load_settings  # noqa: E402
from odz_app.formats import Kind, classify, size_bytes  # noqa: E402
from odz_app.preview import PreviewError, load_preview  # noqa: E402

PLAN = [  # (label, filter, how many)
    ("csv-datastore", lambda r: classify(r) is Kind.CSV and r.get("datastore_active") in (True, "true"), 5),
    ("csv-file-small", lambda r: classify(r) is Kind.CSV and r.get("datastore_active") not in (True, "true")
     and (size_bytes(r) or 0) < 20e6, 3),
    ("csv-file-large", lambda r: classify(r) is Kind.CSV and (size_bytes(r) or 0) > 300e6, 1),
    ("parquet", lambda r: classify(r) is Kind.PARQUET, 2),
    ("geojson", lambda r: classify(r) is Kind.GEOJSON, 2),
    ("gpkg", lambda r: classify(r) is Kind.GPKG, 2),
    ("shp", lambda r: classify(r) is Kind.SHP, 1),
    ("wfs", lambda r: classify(r) is Kind.WFS, 2),
    ("wms", lambda r: classify(r) is Kind.WMS, 1),
    ("other", lambda r: classify(r) is Kind.OTHER, 1),
]


def main() -> int:
    settings = load_settings()
    client = CkanClient(settings.ckan_api, settings.user_agent, min_interval_s=settings.min_request_interval_s)
    if len(sys.argv) > 1:
        packages = json.loads(Path(sys.argv[1]).read_text())["result"]["results"]
    else:
        packages = client.all_packages()
    pairs = [(p, r) for p in packages for r in p.get("resources", [])]
    rng = random.Random(20261211)
    results = []
    for label, keep, n in PLAN:
        candidates = [(p, r) for p, r in pairs if keep(r)]
        for pkg, res in rng.sample(candidates, min(n, len(candidates))):
            t0 = time.monotonic()
            row = {"label": label, "dataset": pkg["name"], "resource": res["id"], "kind": classify(res).value}
            try:
                prev = load_preview(client, pkg, res, settings.max_download_mb, settings.preview_rows, settings.max_features)
                row.update(
                    status="ok",
                    rows=None if prev.table is None else len(prev.table),
                    features=None if prev.geo is None else len(prev.geo),
                    crs=prev.source_crs,
                    notes=" ".join(prev.notes),
                )
            except PreviewError as exc:
                row.update(status="refused", error=str(exc))
            except Exception as exc:  # noqa: BLE001
                row.update(status="error", error=f"{type(exc).__name__}: {exc}"[:300])
            row["seconds"] = round(time.monotonic() - t0, 1)
            results.append(row)
            print(f"{row['status']:8} {label:15} {row['seconds']:>5}s {pkg['name'][:55]:55} {row.get('error', row.get('notes', ''))[:110]}")
            time.sleep(1)
    Path("smoke_results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
