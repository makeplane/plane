# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""entrada de avisos (webhooks) de otros sistemas."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from bridge.app import create_app
from bridge.bootstrap import bootstrap
from bridge.config import InboundSource, Settings
from bridge.inbound import build_ticket, lookup
from bridge.service import TicketService

from .test_bridge import RecordingNotifier, created_event

URL = "/webhooks/entrada/tienda"
KEY = {"X-Webhook-Key": "clave"}
NOTICE = {
    "estado": "rechazado",
    "motivo": "tarjeta <vencida>",
    "pedido": {"numero": 1234, "cliente": "Ana", "productos": [{"nombre": "Posnet"}]},
}
SOURCE = {
    "name": "tienda",
    "title": "El checkout falló en el pedido {pedido.numero}",
    "description": "Cliente: {pedido.cliente}\nMotivo: {motivo}\nTeléfono: {pedido.telefono}",
    "external_id": "{pedido.numero}",
    "when": {"estado": ["rechazado", "vencido"]},
}


@pytest.fixture
def project_id(config, client) -> str:
    return bootstrap(config, client, log=lambda _: None)


@pytest.fixture
def service(config, client, project_id) -> TicketService:
    config.inbound = [InboundSource(**SOURCE)]
    return TicketService(config, client, RecordingNotifier(), None, plane_web_url="http://plane.local")


@pytest.fixture
def web(service) -> TestClient:
    settings = Settings(
        plane_base_url="http://plane.local", plane_api_key="k", inbound_keys={"tienda": "clave", "vieja": "clave"}
    )
    return TestClient(create_app(service=service, settings=settings))


def test_notice_creates_a_ticket_that_is_then_triaged(web, plane, project_id, service):
    answer = web.post(URL, json=NOTICE, headers=KEY)
    assert answer.status_code == 200
    assert answer.json() == {"status": "creado", "ref": "TCK-1", "url": "http://plane.local/tienda/browse/TCK-1/"}
    (item,) = plane.items[project_id]
    assert item["name"] == "El checkout falló en el pedido 1234"
    assert item["description_html"] == (
        "<p>Cliente: Ana</p><p>Motivo: tarjeta &lt;vencida&gt;</p><p>Teléfono: (sin dato)</p>"
    )
    assert (item["external_source"], item["external_id"]) == ("webhook-tienda", "1234")
    assert service.handle_event(created_event(item)) == "triaged"
    assert item["labels"] and item["assignees"]


def test_same_notice_twice_creates_one_ticket(web, plane, project_id):
    web.post(URL, json=NOTICE, headers=KEY)
    again = web.post(URL, json=NOTICE, headers=KEY)
    assert (again.status_code, again.json()) == (200, {"status": "repetido"})
    assert len(plane.items[project_id]) == 1


@pytest.mark.parametrize("change", [{"estado": "aprobado"}, {"estado": None}, {"estado": {"otro": 1}}])
def test_other_notices_are_ignored(web, plane, project_id, change):
    answer = web.post(URL, json={**NOTICE, **change}, headers=KEY)
    assert (answer.status_code, answer.json()) == (200, {"status": "ignorado"})
    assert plane.items[project_id] == []


@pytest.mark.parametrize("headers", [{}, {"X-Webhook-Key": ""}, {"X-Webhook-Key": "otra"}])
def test_key_is_required(web, plane, project_id, headers):
    assert web.post(URL, json=NOTICE, headers=headers).status_code == 401
    assert plane.items[project_id] == []


def test_unknown_sources_are_rejected(web):
    assert web.post("/webhooks/entrada/otra", json=NOTICE, headers=KEY).status_code == 401
    # tiene clave, pero ya no está en config.yaml
    assert web.post("/webhooks/entrada/vieja", json=NOTICE, headers=KEY).status_code == 404


def test_source_without_key_is_closed(service):
    web = TestClient(create_app(service=service, settings=Settings(plane_base_url="http://p", plane_api_key="k")))
    assert web.post(URL, json=NOTICE, headers={"X-Webhook-Key": ""}).status_code == 401


def test_bad_notices_are_rejected(web, plane, project_id):
    assert web.post(URL, content=b"hola", headers=KEY).status_code == 400
    assert web.post(URL, json=[NOTICE], headers=KEY).status_code == 400
    answer = web.post(URL, json={**NOTICE, "pedido": {}}, headers=KEY)
    assert answer.status_code == 422 and "pedido.numero" in answer.json()["detail"]
    assert plane.items[project_id] == []


def test_plane_failure_asks_the_sender_to_retry(web, service, monkeypatch):
    service.context()
    monkeypatch.setattr(service.plane._http, "_transport", httpx.MockTransport(lambda _: httpx.Response(500)))
    assert web.post(URL, json=NOTICE, headers=KEY).status_code == 502


def test_lookup():
    assert lookup(NOTICE, "pedido.productos.0.nombre") == "Posnet"
    assert lookup({"pago": False}, "pago") == "false"
    assert lookup({"total": 0}, "total") == "0"
    for path in ["pedido", "pedido.productos.5.nombre", "pedido.productos.nombre", "motivo.largo", "__class__"]:
        assert lookup(NOTICE, path) is None


def test_optional_parts():
    source = InboundSource(
        name="tienda", title="{t}", external_id="{id}", priority="urgent", when={"pago": False, "codigo": [1, 2]}
    )
    assert source.when == {"pago": ["false"], "codigo": ["1", "2"]}
    ticket = build_ticket(source, {"t": "a\n" + "b" * 300, "id": 7})
    assert ticket["priority"] == "urgent" and len(ticket["name"]) == 200 and "\n" not in ticket["name"]


@pytest.mark.parametrize("change", [{"name": "Mi Tienda"}, {"external_id": "fijo"}, {"wen": {}}, {"title": ""}])
def test_config_mistakes_are_reported(change):
    with pytest.raises(ValidationError):
        InboundSource(**{**SOURCE, **change})


def test_keys_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("INBOUND_MI_TIENDA_KEY", "abc")
    monkeypatch.setenv("INBOUND_VACIA_KEY", "")
    assert Settings.from_env().inbound_keys == {"mi-tienda": "abc"}
