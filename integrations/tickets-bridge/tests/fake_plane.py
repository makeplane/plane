# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""plane de mentira en memoria: imita /api/v1 a través de httpx.MockTransport."""

from __future__ import annotations

import json
import re
import uuid

import httpx

DEFAULT_STATES = [
    ("Backlog", "backlog"),
    ("Todo", "unstarted"),
    ("In Progress", "started"),
    ("Done", "completed"),
    ("Cancelled", "cancelled"),
]


class FakePlane:
    def __init__(self, slug: str = "tienda", members: list[str] | None = None, page_size: int = 100):
        self.slug = slug
        self.page_size = page_size
        self.members = [{"id": str(uuid.uuid4()), "email": e} for e in (members or [])]
        self.projects: list[dict] = []
        self.states: dict[str, list[dict]] = {}
        self.labels: dict[str, list[dict]] = {}
        self.project_members: dict[str, set[str]] = {}
        self.items: dict[str, list[dict]] = {}
        self.comments: list[dict] = []
        self.uploads: list[dict] = []
        self.requests: list[tuple[str, str]] = []

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def member_id(self, email: str) -> str:
        return next(m["id"] for m in self.members if m["email"] == email)

    def state_id(self, project_id: str, group: str) -> str:
        return next(s["id"] for s in self.states[project_id] if s["group"] == group)

    def add_project(self, name: str = "Tickets", identifier: str = "TCK") -> str:
        project_id = str(uuid.uuid4())
        self.projects.append({"id": project_id, "name": name, "identifier": identifier})
        self.states[project_id] = [{"id": str(uuid.uuid4()), "name": n, "group": g} for n, g in DEFAULT_STATES]
        self.labels[project_id] = []
        self.project_members[project_id] = set()
        self.items[project_id] = []
        return project_id

    def add_item(self, project_id: str, **fields) -> dict:
        item = {
            "id": str(uuid.uuid4()),
            "sequence_id": len(self.items[project_id]) + 1,
            "project": project_id,
            "name": "",
            "description_html": "",
            "priority": "none",
            "labels": [],
            "assignees": [],
            "state": self.state_id(project_id, "backlog"),
            **fields,
        }
        self.items[project_id].append(item)
        return item

    # -- rutas ---------------------------------------------------------------------

    def _paginate(self, request: httpx.Request, rows: list[dict]) -> httpx.Response:
        page = int(request.url.params.get("cursor", "0"))
        size = min(int(request.url.params.get("per_page", "100")), self.page_size)
        chunk = rows[page * size : (page + 1) * size]
        more = (page + 1) * size < len(rows)
        return httpx.Response(200, json={"results": chunk, "next_cursor": str(page + 1), "next_page_results": more})

    def handle(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/uploads":
            # acá no tiene que llegar la clave de plane
            assert "X-Api-Key" not in request.headers
            self.uploads[-1].update(url=str(request.url), body=request.content)
            return httpx.Response(204)
        assert request.headers.get("X-Api-Key"), "missing API key"
        path = request.url.path
        prefix = f"/api/v1/workspaces/{self.slug}"
        assert path.startswith(prefix), path
        path = path[len(prefix) :]
        method = request.method
        self.requests.append((method, path))
        body = json.loads(request.content) if request.content else {}

        if path == "/members/":
            return httpx.Response(200, json=self.members)
        if path == "/projects/":
            if method == "GET":
                return self._paginate(request, self.projects)
            pid = self.add_project(body["name"], body["identifier"])
            project = next(p for p in self.projects if p["id"] == pid)
            project.update(body)
            return httpx.Response(201, json=project)

        if by_ref := re.fullmatch(r"/work-items/([A-Z]+)-(\d+)/", path):
            found = [i for items in self.items.values() for i in items if str(i["sequence_id"]) == by_ref[2]]
            return httpx.Response(200, json=found[0]) if found else httpx.Response(404, json={"error": "not found"})

        if attachment := re.fullmatch(r"/projects/[^/]+/work-items/([^/]+)/attachments/(?:([^/]+)/)?", path):
            if method == "PATCH":
                self.uploads[-1]["confirmed"] = attachment[2] == self.uploads[-1]["external_id"]
                return httpx.Response(204)
            if body["type"] == "application/x-msdownload":
                return httpx.Response(400, json={"error": "Invalid file type."})
            if any(u["external_id"] == body["external_id"] for u in self.uploads):
                return httpx.Response(409, json={"error": "already exists", "id": body["external_id"]})
            self.uploads.append({"item": attachment[1], **body})
            upload = {"url": "http://localhost:9000/uploads", "fields": {"key": "clave-del-archivo"}}
            return httpx.Response(200, json={"upload_data": upload, "asset_id": body["external_id"]})

        m = re.fullmatch(
            r"/projects/([^/]+)/(states|labels|project-members|work-items)/(?:([^/]+)/)?(comments/)?", path
        )
        assert m, f"unexpected path {path}"
        pid, kind, obj_id, comments = m.groups()

        if kind == "states":
            if method == "GET":
                return self._paginate(request, self.states[pid])
            state = {"id": str(uuid.uuid4()), **body}
            self.states[pid].append(state)
            return httpx.Response(201, json=state)
        if kind == "labels":
            if method == "GET":
                return self._paginate(request, self.labels[pid])
            if method == "PATCH":
                label = next(label for label in self.labels[pid] if label["id"] == obj_id)
                label.update(body)
                return httpx.Response(200, json=label)
            label = {"id": str(uuid.uuid4()), **body}
            self.labels[pid].append(label)
            return httpx.Response(201, json=label)
        if kind == "project-members":
            if method == "GET":
                return httpx.Response(200, json=[m for m in self.members if m["id"] in self.project_members[pid]])
            self.project_members[pid].add(body["member"])
            return httpx.Response(201, json=body)

        # tickets
        if comments:
            if method == "GET":
                return self._paginate(request, [c for c in self.comments if c["item"] == obj_id])
            self.comments.append({"item": obj_id, **body})
            return httpx.Response(201, json={"id": str(uuid.uuid4()), **body})
        if obj_id is None:
            if method == "GET":
                return self._paginate(request, self.items[pid])
            external = (body.get("external_source"), body.get("external_id"))
            same = [i for i in self.items[pid] if (i.get("external_source"), i.get("external_id")) == external]
            if all(external) and same:
                return httpx.Response(409, json={"error": "already exists", "id": same[0]["id"]})
            return httpx.Response(201, json=self.add_item(pid, **body))
        item = next((i for i in self.items[pid] if i["id"] == obj_id), None)
        if item is None:
            return httpx.Response(404, json={"error": "not found"})
        if method == "PATCH":
            item.update(body)
        return httpx.Response(200, json=item)
