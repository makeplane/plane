# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from bridge.app import create_app
from bridge.bootstrap import bootstrap
from bridge.config import BridgeConfig, Settings, load_config
from bridge.notifier import ChatNotifier
from bridge.plane_client import PlaneClient
from bridge.service import TicketService
from bridge.signature import sign, verify_signature
from bridge.triage import AITriage, triage, triage_with_rules

from .fake_plane import FakePlane

EXAMPLE_CONFIG = Path(__file__).resolve().parent.parent / "config.example.yaml"


@pytest.fixture
def config() -> BridgeConfig:
    cfg = load_config(EXAMPLE_CONFIG)
    cfg.workspace_slug = "tienda"
    return cfg


@pytest.fixture
def plane(config: BridgeConfig) -> FakePlane:
    emails = [m.email for t in config.teams for m in t.members]
    return FakePlane(slug="tienda", members=emails)


@pytest.fixture
def client(plane: FakePlane) -> PlaneClient:
    return PlaneClient("http://plane.local", "test-key", "tienda", transport=plane.transport)


class RecordingNotifier(ChatNotifier):
    def __init__(self):
        super().__init__("slack", "http://chat.local")
        self.messages: list[str] = []

    def send(self, text: str) -> None:
        self.messages.append(text)


class FakeModel:
    def __init__(self, answer: AITriage | None):
        self.answer = answer
        self.calls: list[tuple[str, str]] = []

    def classify(self, system: str, ticket: str) -> AITriage | None:
        self.calls.append((system, ticket))
        return self.answer


def make_service(config, client, model=None, notifier=None) -> TicketService:
    return TicketService(config, client, notifier or RecordingNotifier(), model, plane_web_url="http://plane.local")


# -- config ---------------------------------------------------------------------------


def test_example_config_is_valid(config: BridgeConfig):
    assert {t.key for t in config.teams} == {"dev", "atencion", "marketing"}


def test_config_rejects_unknown_team_in_rule(config: BridgeConfig):
    data = config.model_dump()
    data["rules"].append({"keywords": ["x"], "team": "ventas"})
    with pytest.raises(ValueError, match="unknown team"):
        BridgeConfig.model_validate(data)


# -- signature ------------------------------------------------------------------------


def test_signature_matches_plane_format():
    payload = {"event": "issue", "action": "created", "data": {"id": "1", "name": "ñandú"}}
    body = json.dumps(payload).encode()  # same as Plane: json.dumps with default separators
    assert verify_signature("s3cret", body, sign("s3cret", body))
    # Same JSON re-encoded compactly by a proxy still verifies.
    compact = json.dumps(payload, separators=(",", ":")).encode()
    assert verify_signature("s3cret", compact, sign("s3cret", body))


def test_signature_rejects_wrong_or_missing():
    body = b'{"a": 1}'
    assert not verify_signature("s3cret", body, sign("other", body))
    assert not verify_signature("s3cret", body, None)
    assert not verify_signature("", body, sign("", body))


# -- rules ----------------------------------------------------------------------------


def test_rules_route_and_raise_priority(config: BridgeConfig):
    result = triage_with_rules(config, "El checkout de la web no funciona")
    assert result.team == "dev"
    assert result.category == "bug"
    assert result.priority == "urgent"


def test_rules_match_whole_words_only(config: BridgeConfig):
    # "api" must not match inside "rapido".
    result = triage_with_rules(config, "Necesito algo rapido")
    assert result.team == config.default_team
    assert result.priority == config.default_priority


def test_rules_marketing(config: BridgeConfig):
    result = triage_with_rules(config, "Banner para la campaña de verano")
    assert (result.team, result.category) == ("marketing", "contenido")


def test_ai_overrides_rules_and_ignores_unknown_keys(config: BridgeConfig):
    model = FakeModel(AITriage(team="ventas", category="contenido", priority="high", skills=["redes"], reason="r"))
    result = triage(config, {"name": "algo del checkout"}, model)
    assert result.source == "ai"
    assert result.team == "dev"  # unknown AI team falls back to the rule result
    assert result.category == "contenido"
    assert result.priority == "high"
    system, ticket = model.calls[0]
    assert "dev:" in system and "<ticket>" in ticket


def test_ai_failure_falls_back_to_rules(config: BridgeConfig):
    result = triage(config, {"name": "reclamo de un cliente"}, FakeModel(None))
    assert result.source == "rules"
    assert result.team == "atencion"


# -- bootstrap ------------------------------------------------------------------------


def test_bootstrap_is_idempotent(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    labels = {l["name"] for l in plane.labels[project_id]}
    assert "Equipo: Desarrollo" in labels and "Tipo: Error" in labels
    assert {"Esperando respuesta", "En revisión"} <= {s["name"] for s in plane.states[project_id]}
    assert len(plane.project_members[project_id]) == 8

    counts = (len(plane.projects), len(plane.labels[project_id]), len(plane.states[project_id]))
    bootstrap(config, client, log=lambda _: None)
    assert (len(plane.projects), len(plane.labels[project_id]), len(plane.states[project_id])) == counts


# -- service --------------------------------------------------------------------------


def created_event(item: dict) -> dict:
    return {"event": "issue", "action": "created", "data": {"id": item["id"], "project": item["project"]}}


def test_new_ticket_is_triaged_assigned_and_announced(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    busy = plane.member_id("dev1@tiendanegocio.com")
    for _ in range(3):
        plane.add_item(project_id, name="otro", assignees=[busy])
    item = plane.add_item(project_id, name="Error en el login de la web", description_html="<p>no anda</p>")

    notifier = RecordingNotifier()
    service = make_service(config, client, notifier=notifier)
    assert service.handle_event(created_event(item)) == "triaged"

    label_names = {l["id"]: l["name"] for l in plane.labels[project_id]}
    assert {label_names[i] for i in item["labels"]} == {"Equipo: Desarrollo", "Tipo: Error"}
    assert item["priority"] == "urgent"
    # dev1 has 3 open tickets, so someone from dev with fewer is chosen.
    assert item["assignees"] and item["assignees"][0] != busy
    assert plane.comments and "Triage automático" in plane.comments[0]["comment_html"]
    assert notifier.messages and notifier.messages[0].startswith("🚨 URGENTE TCK-")
    assert "http://plane.local/tienda/browse/TCK-" in notifier.messages[0]


def test_skills_win_over_load(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    item = plane.add_item(project_id, name="Post para instagram")
    model = FakeModel(AITriage(team="marketing", category="contenido", priority="low", skills=["redes"], reason="r"))
    make_service(config, client, model=model).handle_event(created_event(item))
    assert item["assignees"] == [plane.member_id("mkt2@tiendanegocio.com")]


def test_manual_choices_are_respected(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    chosen = plane.member_id("atc3@tiendanegocio.com")
    item = plane.add_item(project_id, name="Una consulta", priority="high", assignees=[chosen])
    make_service(config, client).handle_event(created_event(item))
    assert item["assignees"] == [chosen]
    assert item["priority"] == "high"  # rules said medium; never lowered


def test_full_members_are_skipped(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    for member in config.team("marketing").members:
        for _ in range(member.max_open):
            plane.add_item(project_id, name="x", assignees=[plane.member_id(member.email)])
    item = plane.add_item(project_id, name="Banner nuevo")
    make_service(config, client).handle_event(created_event(item))
    assert item["assignees"] == []


def test_completed_tickets_do_not_count_as_load(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    done = plane.state_id(project_id, "completed")
    mkt1 = plane.member_id("mkt1@tiendanegocio.com")
    for _ in range(20):
        plane.add_item(project_id, name="viejo", assignees=[mkt1], state=done)
    plane.add_item(project_id, name="abierto", assignees=[plane.member_id("mkt2@tiendanegocio.com")])
    item = plane.add_item(project_id, name="Newsletter de diciembre")
    make_service(config, client).handle_event(created_event(item))
    assert item["assignees"] == [mkt1]


def test_pagination_is_followed(config, plane, client):
    plane.page_size = 2
    project_id = bootstrap(config, client, log=lambda _: None)
    assert len(client.list_labels(project_id)) == len(config.teams) + len(config.categories)


def test_other_projects_and_events_are_ignored(config, plane, client):
    bootstrap(config, client, log=lambda _: None)
    other = plane.add_project("Otro", "OTR")
    item = plane.add_item(other, name="web caída")
    service = make_service(config, client)
    assert service.handle_event(created_event(item)) == "ignored: other project"
    assert service.handle_event({"event": "cycle", "action": "created", "data": {}}) == "ignored"
    assert item["labels"] == []


def test_completion_is_announced(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    item = plane.add_item(project_id, name="Arreglar banner")
    notifier = RecordingNotifier()
    service = make_service(config, client, notifier=notifier)
    event = {
        "event": "issue",
        "action": "updated",
        "data": {**item, "state": {"id": "s", "group": "completed"}},
        "activity": {"field": "state_id"},
    }
    assert service.handle_event(event) == "notified"
    assert notifier.messages[0].startswith("✅ Resuelto: TCK-")
    # Our own label/priority edits must not trigger anything (no loops).
    assert service.handle_event({**event, "activity": {"field": "labels"}}) == "ignored"


# -- notifier -------------------------------------------------------------------------


def test_notifier_payload_shapes_and_failures():
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(500)

    ChatNotifier("discord", "http://x", transport=httpx.MockTransport(handler)).send("hola")
    ChatNotifier("slack", "http://x", transport=httpx.MockTransport(handler)).send("hola")
    ChatNotifier("none", "http://x", transport=httpx.MockTransport(handler)).send("hola")
    assert sent == [{"content": "hola"}, {"text": "hola"}]  # 500s are logged, not raised


# -- HTTP endpoint --------------------------------------------------------------------


def test_webhook_endpoint(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    item = plane.add_item(project_id, name="Reclamo por un envío")
    settings = Settings(plane_base_url="http://plane.local", plane_api_key="k", webhook_secret="s3cret")
    app = create_app(service=make_service(config, client), settings=settings)
    http = TestClient(app)

    body = json.dumps(created_event(item)).encode()
    assert http.post("/webhooks/plane", content=body, headers={"X-Plane-Signature": "bad"}).status_code == 401

    response = http.post("/webhooks/plane", content=body, headers={"X-Plane-Signature": sign("s3cret", body)})
    assert response.status_code == 200
    assert item["assignees"]  # background task ran
    assert http.get("/health").json() == {"status": "ok"}
