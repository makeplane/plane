# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What the assistant can do. A tool reads or writes through ``gateway.call_api``; a writing
tool also builds the card its user approves, from real data."""

# Python imports
import re
import uuid
from dataclasses import dataclass
from datetime import date

# Django imports
from django.utils.html import escape

# Module imports
from plane.assistant.gateway import ToolError, call_api
from plane.db.models import User, WorkspaceMember
from plane.db.models.project import ROLE

PRIORITIES = ("urgent", "high", "medium", "low", "none")
OPEN_GROUPS = "backlog,unstarted,started"
LIMIT = 25
NO_PROJECT = "00000000-0000-0000-0000-000000000000"


@dataclass
class Context:
    user: object
    workspace: object
    role: int

    @property
    def base(self) -> str:
        return f"/api/workspaces/{self.workspace.slug}"

    def get(self, path, **params):
        return call_api(self.user, "get", f"{self.base}/{path}", params=params or None)

    def post(self, path, data):
        return call_api(self.user, "post", f"{self.base}/{path}", data=data)

    def patch(self, path, data):
        return call_api(self.user, "patch", f"{self.base}/{path}", data=data)


def context_for(user, workspace) -> Context:
    member = WorkspaceMember.objects.filter(workspace=workspace, member=user, is_active=True).first()
    if member is None:
        raise ToolError("You are not a member of this workspace.")
    return Context(user=user, workspace=workspace, role=member.role)


@dataclass(frozen=True)
class Tool:
    name: str
    domain: str
    description: str
    parameters: dict
    run: callable
    # set for a tool that changes something: returns what the approval card shows
    preview: callable = None
    # guests read and comment; creating, editing and timing work is for members
    min_role: int = ROLE.GUEST.value

    @property
    def writes(self) -> bool:
        return self.preview is not None

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {"name": self.name, "description": self.description, "parameters": self.parameters},
        }


def _object(required=(), **properties) -> dict:
    return {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}


TEXT = {"type": "string"}
KEY = {"type": "string", "description": "Work item key such as ABC-12."}
PROJECT = {"type": "string", "description": "Project id, from list_projects."}
DATE = {"type": "string", "description": "YYYY-MM-DD, or empty to clear."}


def _uuid(value, what: str) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except ValueError:
        raise ToolError(f"{what} must be an id returned by another tool.")


def _date(value):
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise ToolError("Dates are written YYYY-MM-DD.")


def _html(text: str) -> str:
    return "".join(f"<p>{escape(line)}</p>" for line in str(text).splitlines() if line.strip()) or "<p></p>"


def _plain(html: str, limit=800) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()[:limit]


def _results(body) -> list:
    return body.get("results", []) if isinstance(body, dict) else list(body or [])


def _names(user_ids) -> dict:
    rows = User.objects.filter(pk__in=[i for i in user_ids if i]).values_list("pk", "display_name")
    return {str(pk): name for pk, name in rows}


# reading


def _projects(ctx) -> list:
    # the list also shows public projects the user has not joined; the tools work inside joined ones
    return [row for row in _results(ctx.get("projects/")) if row.get("member_role")]


def list_projects(ctx, args):
    return [{"id": str(p["id"]), "key": p["identifier"], "name": p["name"]} for p in _projects(ctx)]


def _states(ctx, project_id) -> list:
    return _results(ctx.get(f"projects/{project_id}/states/"))


def list_states(ctx, args):
    project = _uuid(args.get("project_id"), "project_id")
    return [{"id": str(s["id"]), "name": s["name"], "group": s["group"]} for s in _states(ctx, project)]


def _members(ctx, project_id) -> list:
    rows = _results(ctx.get(f"projects/{project_id}/members/"))
    ids = [str(row["member"]) for row in rows]
    names = _names(ids)
    return [{"id": i, "name": names.get(i, "")} for i in ids]


def list_members(ctx, args):
    return _members(ctx, _uuid(args.get("project_id"), "project_id"))


def search_work_items(ctx, args):
    project = args.get("project_id")
    pid = _uuid(project, "project_id") if project else NO_PROJECT
    params = {"search": str(args.get("query") or ""), "workspace_search": "false" if project else "true"}
    rows = _results(ctx.get(f"projects/{pid}/search-issues/", **params))[:LIMIT]
    return [
        {
            "key": f"{row['project__identifier']}-{row['sequence_id']}",
            "title": row["name"],
            "state": row.get("state__name"),
        }
        for row in rows
    ]


def my_work_items(ctx, args):
    params = {"assignees": str(ctx.user.id), "per_page": LIMIT, "order_by": "target_date"}
    if not args.get("include_done"):
        params["state_group"] = OPEN_GROUPS
    rows = _results(ctx.get(f"user-issues/{ctx.user.id}/", **params))
    keys = {str(p["id"]): p["identifier"] for p in _projects(ctx)}
    states = {}
    for project in {str(row["project_id"]) for row in rows} & keys.keys():
        states.update({str(s["id"]): s["name"] for s in _states(ctx, project)})
    return [
        {
            "key": f"{keys.get(str(row['project_id']), '?')}-{row['sequence_id']}",
            "title": row["name"],
            "state": states.get(str(row.get("state_id"))),
            "priority": row.get("priority"),
            "due": row.get("target_date"),
        }
        for row in rows
    ]


def _find(ctx, key):
    """The item behind a key such as ABC-12, read through the API so its permissions apply."""
    identifier, separator, number = str(key or "").strip().upper().rpartition("-")
    if not separator or not number.isdigit() or not identifier.isalnum():
        raise ToolError("A work item key looks like ABC-12.")
    item = ctx.get(f"work-items/{identifier}-{number}/")
    return f"{identifier}-{number}", item


def get_work_item(ctx, args):
    key, item = _find(ctx, args.get("key"))
    project, pk = str(item["project_id"]), str(item["id"])
    states = {str(s["id"]): s["name"] for s in _states(ctx, project)}
    names = _names([str(i) for i in item.get("assignee_ids") or []])
    comments = _results(ctx.get(f"projects/{project}/issues/{pk}/comments/"))[-10:]
    return {
        "key": key,
        "project_id": project,
        "title": item.get("name"),
        "description": _plain(item.get("description_html"), 2000),
        "state": states.get(str(item.get("state_id"))),
        "priority": item.get("priority"),
        "assignees": list(names.values()),
        "start": item.get("start_date"),
        "due": item.get("target_date"),
        "comments": [
            {"by": (c.get("actor_detail") or {}).get("display_name"), "text": _plain(c.get("comment_html"), 400)}
            for c in comments
        ],
    }


def my_timers(ctx, args):
    body = ctx.get("time-logs/active-timer/")
    return [
        {
            "key": f"{t['project_identifier']}-{t['issue_sequence_id']}",
            "title": t["issue_name"],
            "seconds": t["elapsed_seconds"],
            "running": t["is_running"],
        }
        for t in body.get("active_timers", [])
    ]


def work_item_time(ctx, args):
    key, item = _find(ctx, args.get("key"))
    body = ctx.get(f"projects/{item['project_id']}/issues/{item['id']}/time-logs/")
    if isinstance(body, dict):
        return {"key": key, **{k: v for k, v in body.items() if k != "results"}, "logs": _results(body)[:LIMIT]}
    return {"key": key, "logs": body[:LIMIT]}


def my_ai_usage(ctx, args):
    body = ctx.get("ai-usage/")
    return {"me": body.get("me"), "workspace": body.get("workspace"), "blocked": body.get("blocked")}


# changing

FIELDS = {"name": "title", "state_id": "state", "priority": "priority", "assignee_ids": "assignees",
          "start_date": "start", "target_date": "due"}  # fmt: skip


def _changes(ctx, project_id, args) -> dict:
    """The request body of the fields present in ``args``."""
    data = {}
    if args.get("name") is not None:
        name = str(args["name"]).strip()
        if not name:
            raise ToolError("A title cannot be empty.")
        data["name"] = name[:255]
    if args.get("state_id"):
        state = _uuid(args["state_id"], "state_id")
        if state not in {str(s["id"]) for s in _states(ctx, project_id)}:
            raise ToolError("This state is not of this project; use list_states.")
        data["state_id"] = state
    if args.get("priority"):
        if args["priority"] not in PRIORITIES:
            raise ToolError(f"priority is one of {', '.join(PRIORITIES)}.")
        data["priority"] = args["priority"]
    if args.get("assignee_ids") is not None:
        ids = [_uuid(i, "assignee_ids") for i in args["assignee_ids"]]
        known = {m["id"] for m in _members(ctx, project_id)}
        if set(ids) - known:
            raise ToolError("An assignee is not a member of this project; use list_members.")
        data["assignee_ids"] = ids
    for field in ("start_date", "target_date"):
        if field in args:
            data[field] = _date(args[field])
    return data


def _readable(ctx, project_id, field, value):
    """The value as a person reads it."""
    if value in (None, "", []):
        return None
    if field == "state_id":
        return next((s["name"] for s in _states(ctx, project_id) if str(s["id"]) == str(value)), None)
    if field == "assignee_ids":
        return "، ".join(_names([str(i) for i in value]).values())
    return str(value)


def _project(ctx, project_id) -> dict:
    project = next((p for p in _projects(ctx) if str(p["id"]) == project_id), None)
    if project is None:
        raise ToolError("Not a project you are a member of; use list_projects.")
    return project


def preview_create(ctx, args):
    project = _project(ctx, _uuid(args.get("project_id"), "project_id"))
    pid = str(project["id"])
    data = _changes(ctx, pid, args)
    if not data.get("name"):
        raise ToolError("A new work item needs a title.")
    changes = [
        {"field": FIELDS[field], "to": _readable(ctx, pid, field, value)}
        for field, value in data.items()
        if value not in (None, "", [])
    ]
    if args.get("description"):
        changes.append({"field": "description", "to": str(args["description"])[:600]})
    return {"target": f"{project['identifier']} · {project['name']}", "changes": changes}


def create_work_item(ctx, args):
    project = _project(ctx, _uuid(args.get("project_id"), "project_id"))
    data = _changes(ctx, str(project["id"]), args)
    if args.get("description"):
        data["description_html"] = _html(args["description"])
    item = ctx.post(f"projects/{project['id']}/issues/", data)
    return {"key": f"{project['identifier']}-{item['sequence_id']}", "title": item["name"]}


def preview_update(ctx, args):
    key, item = _find(ctx, args.get("key"))
    pid = str(item["project_id"])
    data = _changes(ctx, pid, args)
    if not data:
        raise ToolError("Nothing to change was given.")
    changes = [
        {
            "field": FIELDS[field],
            "from": _readable(ctx, pid, field, item.get(field)),
            "to": _readable(ctx, pid, field, value),
        }
        for field, value in data.items()
    ]
    return {"target": f"{key} · {item['name']}", "changes": changes}


def update_work_item(ctx, args):
    key, item = _find(ctx, args.get("key"))
    pid = str(item["project_id"])
    ctx.patch(f"projects/{pid}/issues/{item['id']}/", _changes(ctx, pid, args))
    return {"key": key, "updated": True}


def preview_comment(ctx, args):
    key, item = _find(ctx, args.get("key"))
    text = str(args.get("text") or "").strip()
    if not text:
        raise ToolError("A comment cannot be empty.")
    return {"target": f"{key} · {item['name']}", "changes": [{"field": "comment", "to": text[:2000]}]}


def add_comment(ctx, args):
    key, item = _find(ctx, args.get("key"))
    text = str(args.get("text") or "").strip()[:2000]
    if not text:
        raise ToolError("A comment cannot be empty.")
    ctx.post(f"projects/{item['project_id']}/issues/{item['id']}/comments/", {"comment_html": _html(text)})
    return {"key": key, "commented": True}


def preview_timer(ctx, args):
    key, item = _find(ctx, args.get("key"))
    return {"target": f"{key} · {item['name']}", "changes": []}


def _timer(ctx, args, action):
    key, item = _find(ctx, args.get("key"))
    data = {"description": str(args["description"])[:500]} if args.get("description") else {}
    body = ctx.post(f"projects/{item['project_id']}/issues/{item['id']}/time-logs/timer/{action}/", data)
    return {"key": key, "seconds": body.get("duration_seconds"), "done": action}


def start_timer(ctx, args):
    return _timer(ctx, args, "start")


def stop_timer(ctx, args):
    return _timer(ctx, args, "stop")


MEMBER = ROLE.MEMBER.value
ITEM_FIELDS = {
    "name": TEXT,
    "state_id": {"type": "string", "description": "From list_states."},
    "priority": {"type": "string", "enum": list(PRIORITIES)},
    "assignee_ids": {"type": "array", "items": TEXT, "description": "From list_members. Replaces the assignees."},
    "start_date": DATE,
    "target_date": DATE,
}

TOOLS = {
    tool.name: tool
    for tool in (
        Tool("list_projects", "core", "The projects the user is in.", _object(), list_projects),
        Tool(
            "search_work_items",
            "core",
            "Find work items by words of their title or their number.",
            _object(query=TEXT, project_id=PROJECT),
            search_work_items,
        ),
        Tool(
            "my_work_items",
            "core",
            "Work items assigned to the user, by due date. Open ones unless include_done.",
            _object(include_done={"type": "boolean"}),
            my_work_items,
        ),
        Tool(
            "get_work_item",
            "core",
            "Everything about one work item, with its latest comments.",
            _object(required=["key"], key=KEY),
            get_work_item,
        ),
        Tool(
            "list_states",
            "project",
            "The workflow states of a project.",
            _object(required=["project_id"], project_id=PROJECT),
            list_states,
        ),
        Tool(
            "list_members",
            "project",
            "The members of a project.",
            _object(required=["project_id"], project_id=PROJECT),
            list_members,
        ),
        Tool(
            "create_work_item",
            "editing",
            "Create a work item. The user approves it first.",
            _object(required=["project_id", "name"], project_id=PROJECT, description=TEXT, **ITEM_FIELDS),
            create_work_item,
            preview_create,
            MEMBER,
        ),
        Tool(
            "update_work_item",
            "editing",
            "Change title, state, priority, assignees or dates of a work item. The user approves it first.",
            _object(required=["key"], key=KEY, **ITEM_FIELDS),
            update_work_item,
            preview_update,
            MEMBER,
        ),
        Tool(
            "add_comment",
            "editing",
            "Comment on a work item. The user approves it first.",
            _object(required=["key", "text"], key=KEY, text=TEXT),
            add_comment,
            preview_comment,
        ),
        Tool("my_timers", "time", "The user's running and paused timers.", _object(), my_timers),
        Tool(
            "work_item_time",
            "time",
            "Time logged on a work item.",
            _object(required=["key"], key=KEY),
            work_item_time,
        ),
        Tool(
            "start_timer",
            "time",
            "Start the user's timer on a work item. The user approves it first.",
            _object(required=["key"], key=KEY),
            start_timer,
            preview_timer,
            MEMBER,
        ),
        Tool(
            "stop_timer",
            "time",
            "Stop the user's timer on a work item and log the time. The user approves it first.",
            _object(required=["key"], key=KEY, description=TEXT),
            stop_timer,
            preview_timer,
            MEMBER,
        ),
        Tool("my_ai_usage", "usage", "The user's own AI token use and what is left.", _object(), my_ai_usage),
    )
}

DOMAINS = {
    "project": "states and members of a project",
    "editing": "create and change work items, add comments",
    "time": "timers and logged time",
    "usage": "the user's AI token quota",
}
MAX_DOMAIN_TOOLS = 8
FIND_TOOLS = "find_tools"


def allowed(tool: Tool, role: int) -> bool:
    return role >= tool.min_role


def opened(domains: list, role: int) -> list:
    """The tools of the open domains, newest domain first, up to the cap."""
    chosen = []
    for domain in reversed(domains):
        tools = [t for t in TOOLS.values() if t.domain == domain and allowed(t, role)]
        if len(chosen) + len(tools) <= MAX_DOMAIN_TOOLS:
            chosen += tools
    return chosen


def offered(domains: list, role: int) -> dict:
    """What the model sees on one call."""
    tools = [t for t in TOOLS.values() if t.domain == "core" and allowed(t, role)]
    return {t.name: t for t in tools + opened(domains, role)}


def find_schema(role: int) -> dict:
    available = {
        d: text for d, text in DOMAINS.items() if any(t.domain == d and allowed(t, role) for t in TOOLS.values())
    }
    listing = "; ".join(f"{name}: {text}" for name, text in available.items())
    return {
        "type": "function",
        "function": {
            "name": FIND_TOOLS,
            "description": f"Open more tools when the ones you have do not cover the request. Domains: {listing}.",
            "parameters": _object(required=["domain"], domain={"type": "string", "enum": list(available)}),
        },
    }
