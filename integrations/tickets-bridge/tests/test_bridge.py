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
from bridge.keywords import find_keywords
from bridge.notifier import ChatNotifier
from bridge.plane_client import PlaneClient, PlaneError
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


def ai_answer(**fields) -> AITriage:
    defaults = {
        "category": "contenido",
        "priority": "low",
        "estimate": "4h",
        "difficulty": 2,
        "skills": [],
        "reason": "r",
    }
    return AITriage(**{**defaults, **fields})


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


def test_config_rejects_unknown_estimate(config: BridgeConfig):
    data = config.model_dump()
    data["categories"][0]["estimate"] = "5 minutos"
    with pytest.raises(ValueError, match="unknown estimate"):
        BridgeConfig.model_validate(data)


def test_config_rejects_unknown_difficulty(config: BridgeConfig):
    data = config.model_dump()
    data["difficulties"] = data["difficulties"][:2]
    with pytest.raises(ValueError, match="unknown difficulty"):
        BridgeConfig.model_validate(data)


# -- firma ----------------------------------------------------------------------------


def test_signature_matches_plane_format():
    payload = {"event": "issue", "action": "created", "data": {"id": "1", "name": "ñandú"}}
    body = json.dumps(payload).encode()  # igual que plane: json.dumps con los separadores por defecto
    assert verify_signature("s3cret", body, sign("s3cret", body))
    # el mismo json compactado por un proxy también se acepta
    compact = json.dumps(payload, separators=(",", ":")).encode()
    assert verify_signature("s3cret", compact, sign("s3cret", body))


def test_signature_rejects_wrong_or_missing():
    body = b'{"a": 1}'
    assert not verify_signature("s3cret", body, sign("other", body))
    assert not verify_signature("s3cret", body, None)
    assert not verify_signature("", body, sign("", body))


# -- palabras clave -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "keyword"),
    [
        ("no carga la pagina", "página"),  # sin tilde
        ("LOS CLIENTES SE QUEJAN", "cliente"),  # mayúsculas y plural
        ("varias devoluciones", "devolución"),
        ("al cliente no le funciona", "no funciona"),  # pronombre en el medio
        ("a varios no les funcionan", "no funciona"),
        ("se nos cayo el sitio", "se cayó"),
    ],
)
def test_keywords_tolerate_everyday_writing(text: str, keyword: str):
    assert find_keywords(text, [keyword]) == {keyword}


@pytest.mark.parametrize(
    ("text", "keyword"),
    [
        ("algo rapido", "api"),  # adentro de otra palabra
        ("no, funciona bien", "no funciona"),  # puntuación en el medio
        ("creo que no\nfunciona bien", "no funciona"),  # el título y la descripción van separados
    ],
)
def test_keywords_do_not_overmatch(text: str, keyword: str):
    assert find_keywords(text, [keyword]) == set()


def test_longer_keyword_hides_the_one_inside():
    keywords = ["urgente", "no es urgente"]
    assert find_keywords("No es urgente", keywords) == {"no es urgente"}
    assert find_keywords("No es urgente. Bueno, sí: urgente", keywords) == set(keywords)


# -- reglas ---------------------------------------------------------------------------


def test_rules_route_and_raise_priority(config: BridgeConfig):
    result = triage_with_rules(config, "El checkout de la web no funciona")
    assert result.team == "dev"
    assert result.category == "bug"
    assert result.priority == "urgent"


def test_rules_match_whole_words_only(config: BridgeConfig):
    # "api" no tiene que coincidir adentro de "rapido"
    result = triage_with_rules(config, "Necesito algo rapido")
    assert result.team == config.default_team
    assert result.priority == config.default_priority


def test_rules_marketing(config: BridgeConfig):
    result = triage_with_rules(config, "Banner para la campaña de verano")
    assert (result.team, result.category) == ("marketing", "contenido")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("el cliente 123 no le funciona la pagina", ("dev", "bug", "high", "1d", 3)),
        ("se nos cayó la pagina", ("dev", "bug", "urgent", "1d", 4)),
        ("Los clientes no pueden pagar", ("dev", "bug", "urgent", "1d", 4)),
        ("un cliente le da error al intentar iniciar sesion", ("dev", "bug", "high", "1d", 3)),
        ("un cliente no puede ingresar", ("dev", "bug", "high", "1d", 3)),
        ("un cliente no puede acceder hace dos dias", ("dev", "bug", "high", "1d", 3)),
        ("un cliente quiere ingresar un reclamo por su pedido", ("atencion", "pedido", "high", "3d", 2)),
        ("un cliente quiere devolver su pedido de la web", ("atencion", "pedido", "medium", "3d", 2)),
        ("Quisiera saber como se hace una factura", ("atencion", "consulta", "high", "1h", 1)),  # fácil y corto
        ("Necesitamos un banner para Instagram", ("marketing", "contenido", "medium", "1d", 2)),
        ("Armar la campaña de verano en redes", ("marketing", "pedido", "medium", "1s", 3)),
        ("Integrar Mercado Libre con el sistema de stock", ("dev", "pedido", "medium", "1s", 4)),
        ("Desarrollar una app nueva desde cero", ("dev", "pedido", "medium", "2s", 5)),
        ("Idea: cambiar el color del sitio, no es urgente", ("dev", "pedido", "low", "3d", 2)),
        ("Hola", ("atencion", None, "medium", "1d", 2)),  # nada coincide: valores por defecto
    ],
)
def test_example_rules_on_real_phrases(config: BridgeConfig, text: str, expected: tuple):
    result = triage_with_rules(config, text)
    assert (result.team, result.category, result.priority, result.estimate, result.difficulty) == expected


@pytest.mark.parametrize(
    ("text", "skills"),
    [
        ("el checkout no funciona", ["frontend"]),
        ("error en el login de la web", ["frontend", "backend"]),
        ("reclamo por un envio", ["reclamos", "envíos"]),
        (
            "un cliente quiere devolver su pedido de la web",
            ["devoluciones", "pedidos"],
        ),  # frontend no, es de otro equipo
        ("Hola", []),
    ],
)
def test_rules_find_skills_of_the_chosen_team(config: BridgeConfig, text: str, skills: list[str]):
    assert triage_with_rules(config, text).skills == skills


def test_quick_tasks_never_change_a_priority_set_by_a_rule(config: BridgeConfig):
    assert triage_with_rules(config, "Necesito acceso al drive").priority == "high"
    assert triage_with_rules(config, "Necesito acceso al drive, sin apuro").priority == "low"
    config.quick_tasks = None
    assert triage_with_rules(config, "Necesito acceso al drive").priority == "medium"


def test_reason_explains_each_decision(config: BridgeConfig):
    reason = triage_with_rules(config, "no me funciona la pagina").reason
    assert "equipo por “página”" in reason
    assert "prioridad por “no funciona”" in reason
    assert "tiempo según el tipo" in reason
    assert "dificultad según el tipo" in reason


def test_estimates_and_difficulty_are_optional(config: BridgeConfig):
    data = config.model_dump()
    data.update(estimates=[], default_estimate=None, difficulties=[], default_difficulty=None, quick_tasks=None)
    for entry in data["categories"] + data["rules"]:
        entry.update(estimate=None, difficulty=None)
    result = triage_with_rules(BridgeConfig.model_validate(data), "no funciona la web")
    assert result.team == "dev"
    assert result.estimate is None and result.difficulty is None


def test_ai_estimate_is_used_only_if_it_exists(config: BridgeConfig):
    item = {"name": "no funciona la web"}
    assert triage(config, item, FakeModel(ai_answer(team="dev", estimate="3d"))).estimate == "3d"
    assert triage(config, item, FakeModel(ai_answer(team="dev", estimate="un rato"))).estimate == "1d"  # de las reglas


def test_ai_difficulty_is_used_only_if_it_exists(config: BridgeConfig):
    item = {"name": "no funciona la web"}
    assert triage(config, item, FakeModel(ai_answer(team="dev", difficulty=5))).difficulty == 5
    assert triage(config, item, FakeModel(ai_answer(team="dev", difficulty=9))).difficulty == 3  # de las reglas


def test_ai_overrides_rules_and_ignores_unknown_keys(config: BridgeConfig):
    model = FakeModel(ai_answer(team="ventas", category="contenido", priority="high"))
    result = triage(config, {"name": "algo del checkout"}, model)
    assert result.source == "ai"
    assert result.team == "dev"  # si la ia inventa un equipo, queda el de las reglas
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
    assert {o.label for o in config.estimates + config.difficulties} <= labels

    counts = (len(plane.projects), len(plane.labels[project_id]), len(plane.states[project_id]))
    bootstrap(config, client, log=lambda _: None)
    assert (len(plane.projects), len(plane.labels[project_id]), len(plane.states[project_id])) == counts


def test_bootstrap_turns_on_only_the_sections_tickets_need(config, plane, client):
    bootstrap(config, client, log=lambda _: None)
    project = plane.projects[0]
    assert project["issue_views_view"] is True
    assert not any(project[section] for section in ("intake_view", "page_view", "cycle_view", "module_view"))


def test_bootstrap_warns_about_skills_nobody_has(config, plane, client):
    messages: list[str] = []
    bootstrap(config, client, log=messages.append)
    assert not any("habilidad" in m for m in messages)
    config.rules[0].skills = ["cobol"]
    bootstrap(config, client, log=messages.append)
    assert any("cobol" in m for m in messages)


# -- servicio -------------------------------------------------------------------------


def created_event(item: dict) -> dict:
    return {"event": "issue", "action": "created", "data": {"id": item["id"], "project": item["project"]}}


def test_new_ticket_is_triaged_assigned_and_announced(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    busy = plane.member_id("dev1@tiendanegocio.com")
    for _ in range(3):
        plane.add_item(project_id, name="otro", assignees=[busy])
    item = plane.add_item(project_id, name="Error en el login de la web", description_html="<p>no anda, urgente</p>")

    notifier = RecordingNotifier()
    service = make_service(config, client, notifier=notifier)
    assert service.handle_event(created_event(item)) == "triaged"

    label_names = {l["id"]: l["name"] for l in plane.labels[project_id]}
    assert {label_names[i] for i in item["labels"]} == {
        "Equipo: Desarrollo",
        "Tipo: Error",
        "Tiempo: 1 día",
        "Dificultad: 3",
    }
    assert item["priority"] == "urgent"
    # dev1 tiene 3 tickets abiertos, así que se elige a alguien de dev con menos
    assert item["assignees"] and item["assignees"][0] != busy
    assert plane.comments and "Triage automático" in plane.comments[0]["comment_html"]
    assert "Tiempo estimado: 1 día" in plane.comments[0]["comment_html"]
    assert "Dificultad: 3 de 5" in plane.comments[0]["comment_html"]
    assert "Tiempo estimado: 1 día · Dificultad: 3/5" in notifier.messages[0]
    assert notifier.messages and notifier.messages[0].startswith("🚨 URGENTE TCK-")
    assert "http://plane.local/tienda/browse/TCK-" in notifier.messages[0]


def test_skills_win_over_load(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    item = plane.add_item(project_id, name="Post para instagram")
    model = FakeModel(ai_answer(team="marketing", skills=["redes"]))
    make_service(config, client, model=model).handle_event(created_event(item))
    assert item["assignees"] == [plane.member_id("mkt2@tiendanegocio.com")]


def test_manual_choices_are_respected(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    chosen = plane.member_id("atc3@tiendanegocio.com")
    item = plane.add_item(project_id, name="Una consulta", priority="high", assignees=[chosen])
    make_service(config, client).handle_event(created_event(item))
    assert item["assignees"] == [chosen]
    assert item["priority"] == "high"  # las reglas decían media; nunca se baja


def test_rules_assign_by_skill(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    frontend = plane.member_id("dev2@tiendanegocio.com")
    plane.add_item(project_id, name="otro", assignees=[frontend])  # tiene más carga que el resto, pero es su habilidad
    item = plane.add_item(project_id, name="El botón de la página no funciona")
    make_service(config, client).handle_event(created_event(item))
    assert item["assignees"] == [frontend]
    assert "Habilidades buscadas: frontend" in plane.comments[0]["comment_html"]


def test_hard_tickets_skip_people_below_that_level(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    service = make_service(config, client)
    expert, junior = plane.member_id("dev1@tiendanegocio.com"), plane.member_id("dev3@tiendanegocio.com")
    plane.add_item(project_id, name="otro", assignees=[expert])
    # los dos tienen "backend" y dev3 está libre, pero recibe solo hasta dificultad 3
    normal = plane.add_item(project_id, name="Error en el login")
    hard = plane.add_item(project_id, name="Migración del login")
    service.handle_event(created_event(normal))
    service.handle_event(created_event(hard))
    assert normal["assignees"] == [junior]
    assert hard["assignees"] == [expert]


def test_difficulty_chosen_by_the_author_is_kept_and_used(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    for member in config.team("dev").members:
        member.max_difficulty = 4
    ids = {l["name"]: l["id"] for l in plane.labels[project_id]}
    item = plane.add_item(project_id, name="Error en el login", labels=[ids["Dificultad: 5"]])
    make_service(config, client).handle_event(created_event(item))
    assert [n for n, i in ids.items() if i in item["labels"] and n.startswith("Dificultad")] == ["Dificultad: 5"]
    assert item["assignees"] == []
    assert "Sin asignar" in plane.comments[0]["comment_html"]


def test_time_chosen_by_the_author_is_kept(config, plane, client):
    project_id = bootstrap(config, client, log=lambda _: None)
    ids = {l["name"]: l["id"] for l in plane.labels[project_id]}
    item = plane.add_item(project_id, name="Banner nuevo", labels=[ids["Tiempo: 2 semanas o más"]])
    make_service(config, client).handle_event(created_event(item))
    assert {n for n, i in ids.items() if i in item["labels"]} == {
        "Equipo: Marketing",
        "Tipo: Contenido",
        "Tiempo: 2 semanas o más",
        "Dificultad: 2",
    }
    assert "Tiempo estimado: 2 semanas o más" in plane.comments[0]["comment_html"]


def test_ticket_is_triaged_even_if_time_labels_are_missing(config, plane, client):
    # servicio actualizado, pero todavía sin volver a correr el bootstrap
    project_id = bootstrap(config, client, log=lambda _: None)
    plane.labels[project_id] = [l for l in plane.labels[project_id] if not l["name"].startswith("Tiempo")]
    item = plane.add_item(project_id, name="Banner nuevo")
    assert make_service(config, client).handle_event(created_event(item)) == "triaged"
    assert len(item["labels"]) == 3  # equipo, tipo y dificultad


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
    assert len(client.list_labels(project_id)) == len(
        config.teams + config.categories + config.estimates + config.difficulties
    )


def test_rate_limit_is_waited_out(monkeypatch):
    waits: list[float] = []
    monkeypatch.setattr("bridge.plane_client.time.sleep", waits.append)
    answers = [httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(429), httpx.Response(200, json=[])]
    client = PlaneClient("http://x", "k", "t", transport=httpx.MockTransport(lambda _: answers.pop(0)))
    assert client.list_members() == []
    assert waits == [7.0, 10.0]


def test_rate_limit_gives_up_eventually(monkeypatch):
    monkeypatch.setattr("bridge.plane_client.time.sleep", lambda _: None)
    client = PlaneClient("http://x", "k", "t", transport=httpx.MockTransport(lambda _: httpx.Response(429)))
    with pytest.raises(PlaneError):
        client.list_members()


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
    # nuestros propios cambios de etiquetas o prioridad no tienen que disparar nada (sin bucles)
    assert service.handle_event({**event, "activity": {"field": "labels"}}) == "ignored"


# -- avisos ---------------------------------------------------------------------------


def test_notifier_payload_shapes_and_failures():
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(500)

    ChatNotifier("discord", "http://x", transport=httpx.MockTransport(handler)).send("hola")
    ChatNotifier("slack", "http://x", transport=httpx.MockTransport(handler)).send("hola")
    ChatNotifier("none", "http://x", transport=httpx.MockTransport(handler)).send("hola")
    assert sent == [{"content": "hola"}, {"text": "hola"}]  # los errores 500 se registran, no cortan el proceso


# -- entrada http ---------------------------------------------------------------------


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
    assert item["assignees"]  # corrió la tarea de fondo
    assert http.get("/health").json() == {"status": "ok"}
