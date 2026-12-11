"""Links out of the app: Renku sessions, the portal, deep links back into the app."""

from __future__ import annotations

from urllib.parse import urlencode


def session_url(renku_url: str, launcher: str, package_name: str, resource_id: str) -> str:
    """launcher = '<namespace>/<project>/<launcher id>'.

    Only PACKAGE_ID and RESOURCE_ID are passed: Renku rejects the whole launch if a
    query parameter isn't an env variable defined on the launcher.
    """
    namespace, project, launcher_id = launcher.strip("/").split("/")
    query = urlencode({"PACKAGE_ID": package_name, "RESOURCE_ID": resource_id})
    return f"{renku_url.rstrip('/')}/p/{namespace}/{project}/sessions/{launcher_id}/start?{query}"


def dataset_page(portal_url: str, package_name: str) -> str:
    return f"{portal_url.rstrip('/')}/dataset/{package_name}"


def deep_link(app_url: str, package_name: str, resource_id: str | None = None) -> str:
    params = {"dataset": package_name}
    if resource_id:
        params["resource"] = resource_id
    return f"{app_url.rstrip('/')}/?{urlencode(params)}"
