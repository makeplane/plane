# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""cliente chico para la api pública de plane (``/api/v1``).

se identifica con un token (``X-Api-Key``), que se crea en plane en
perfil > api tokens.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# plane acepta por defecto 60 pedidos por minuto por clave (API_KEY_RATE_LIMIT)
RATE_LIMIT_RETRIES = 5
RATE_LIMIT_MAX_WAIT = 60.0


class PlaneError(RuntimeError):
    def __init__(self, status_code: int, body: str, url: str):
        super().__init__(f"Plane API {status_code} on {url}: {body[:300]}")
        self.status_code = status_code
        self.body = body


class PlaneClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        workspace_slug: str,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 20.0,
        upload_url: str = "",
    ):
        self._upload_url = upload_url
        # aparte, para no mandarle la clave de plane a donde se guardan los archivos
        self._files = httpx.Client(transport=transport, timeout=60.0)
        self.workspace_slug = workspace_slug
        self._http = httpx.Client(
            base_url=f"{base_url.rstrip('/')}/api/v1/workspaces/{workspace_slug}",
            headers={"X-Api-Key": api_key, "Content-Type": "application/json"},
            transport=transport,
            timeout=timeout,
        )

    def close(self) -> None:
        self._http.close()
        self._files.close()

    # -- base ----------------------------------------------------------------------

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self._http.request(method, path, **kwargs)
        for _ in range(RATE_LIMIT_RETRIES):
            if response.status_code != 429:
                break
            # plane no procesó el pedido, así que repetirlo es seguro
            wait = self._rate_limit_wait(response)
            logger.warning("Plane rate limit reached; retrying in %.0f s", wait)
            time.sleep(wait)
            response = self._http.request(method, path, **kwargs)
        if response.status_code >= 400:
            raise PlaneError(response.status_code, response.text, str(response.request.url))
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    @staticmethod
    def _rate_limit_wait(response: httpx.Response) -> float:
        try:
            seconds = float(response.headers.get("Retry-After", ""))
        except ValueError:
            seconds = 10.0
        return min(max(seconds, 1.0), RATE_LIMIT_MAX_WAIT)

    def _list(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """devuelve todos los elementos de una lista, recorriendo sus páginas."""
        params = {"per_page": 100, **(params or {})}
        items: list[dict[str, Any]] = []
        while True:
            data = self._request("GET", path, params=params)
            if isinstance(data, list):
                return items + data
            items.extend(data.get("results", []))
            if not data.get("next_page_results") or not data.get("next_cursor"):
                return items
            params = {**params, "cursor": data["next_cursor"]}

    # -- workspace -----------------------------------------------------------------

    def list_members(self) -> list[dict[str, Any]]:
        return self._list("/members/")

    def list_projects(self) -> list[dict[str, Any]]:
        return self._list("/projects/")

    def create_project(self, name: str, identifier: str, description: str = "") -> dict[str, Any]:
        return self._request(
            "POST",
            "/projects/",
            json={
                "name": name,
                "identifier": identifier,
                "description": description,
                # las vistas sirven para el tablero de cada equipo; lo demás no hace falta para tickets
                "issue_views_view": True,
                "intake_view": False,
                "page_view": False,
                "cycle_view": False,
                "module_view": False,
            },
        )

    def add_project_member(self, project_id: str, member_id: str, role: int = 15) -> dict[str, Any]:
        return self._request(
            "POST", f"/projects/{project_id}/project-members/", json={"member": member_id, "role": role}
        )

    def list_project_members(self, project_id: str) -> list[dict[str, Any]]:
        return self._list(f"/projects/{project_id}/project-members/")

    # -- estados y etiquetas -------------------------------------------------------

    def list_states(self, project_id: str) -> list[dict[str, Any]]:
        return self._list(f"/projects/{project_id}/states/")

    def create_state(self, project_id: str, name: str, group: str, color: str) -> dict[str, Any]:
        return self._request(
            "POST", f"/projects/{project_id}/states/", json={"name": name, "group": group, "color": color}
        )

    def list_labels(self, project_id: str) -> list[dict[str, Any]]:
        return self._list(f"/projects/{project_id}/labels/")

    def create_label(self, project_id: str, name: str, color: str, description: str = "") -> dict[str, Any]:
        return self._request(
            "POST",
            f"/projects/{project_id}/labels/",
            json={"name": name, "color": color, "description": description},
        )

    def update_label(self, project_id: str, label_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/projects/{project_id}/labels/{label_id}/", json=payload)

    # -- tickets (work items) ------------------------------------------------------

    def list_work_items(self, project_id: str) -> list[dict[str, Any]]:
        return self._list(f"/projects/{project_id}/work-items/")

    def get_work_item(self, project_id: str, item_id: str) -> dict[str, Any]:
        return self._request("GET", f"/projects/{project_id}/work-items/{item_id}/")

    def create_work_item(self, project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/projects/{project_id}/work-items/", json=payload)

    def update_work_item(self, project_id: str, item_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/projects/{project_id}/work-items/{item_id}/", json=payload)

    def get_by_ref(self, ref: str) -> dict[str, Any]:
        """busca un ticket por su número, como TCK-5."""
        return self._request("GET", f"/work-items/{ref}/")

    def list_comments(self, project_id: str, item_id: str) -> list[dict[str, Any]]:
        return self._list(f"/projects/{project_id}/work-items/{item_id}/comments/")

    def add_comment(self, project_id: str, item_id: str, comment_html: str, source: str) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/projects/{project_id}/work-items/{item_id}/comments/",
            json={"comment_html": comment_html, "external_source": source},
        )

    def attach(
        self, project_id: str, item_id: str, name: str, mime: str, content: bytes, source: str, external_id: str
    ) -> str:
        """adjunta un archivo y devuelve su id. plane da una dirección para subirlo y después hay que confirmar."""
        path = f"/projects/{project_id}/work-items/{item_id}/attachments/"
        details = {"name": name, "type": mime, "size": len(content)}
        answer = self._request("POST", path, json={**details, "external_source": source, "external_id": external_id})
        upload = answer["upload_data"]
        url = httpx.URL(upload["url"])
        if self._upload_url:
            # la firma no incluye el servidor, así que se puede entrar por otro lado
            base = httpx.URL(self._upload_url)
            url = url.copy_with(scheme=base.scheme, host=base.host, port=base.port)
        response = self._files.post(url, data=upload["fields"], files={"file": (name, content, mime)})
        if not response.is_success:
            raise PlaneError(response.status_code, response.text, str(url))
        self._request("PATCH", f"{path}{answer['asset_id']}/", json={})
        return str(answer["asset_id"])
