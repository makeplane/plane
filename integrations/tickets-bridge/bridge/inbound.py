# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""entrada para otros sistemas: cada aviso que mandan puede convertirse en un ticket.

qué sistemas pueden entrar y cómo se traduce cada aviso está en ``inbound``, en
``config.yaml``. la clave de cada uno va en el .env: ``INBOUND_TIENDA_KEY``.
"""

from __future__ import annotations

import hmac
import html
import logging
import re
import threading
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from .config import InboundSource, Settings, plain_text
from .plane_client import PlaneError

if TYPE_CHECKING:
    from .service import TicketService

logger = logging.getLogger(__name__)

# {pedido.cliente.nombre} o, en una lista, {productos.0.nombre}
PLACEHOLDER = re.compile(r"\{([\w.-]+)\}")
MAX_TITLE = 200
MAX_EXTERNAL_ID = 255


class MissingField(ValueError):
    """el aviso no trae un dato que hace falta para armar el ticket."""


def lookup(data: Any, path: str) -> str | None:
    """busca un dato adentro del aviso. devuelve None si no está, está vacío o no es un valor simple."""
    for part in path.split("."):
        if isinstance(data, dict):
            data = data.get(part)
        elif isinstance(data, list) and part.isdecimal() and int(part) < len(data):
            data = data[int(part)]
        else:
            return None
    if data is None or isinstance(data, dict | list):
        return None
    return plain_text(data).strip() or None


def fill(template: str, data: dict[str, Any], missing: str | None = None) -> str:
    """reemplaza cada {dato}. si falta uno usa ``missing`` y, sin ``missing``, da error."""

    def value(match: re.Match[str]) -> str:
        found = lookup(data, match[1])
        if found is None and missing is None:
            raise MissingField(f"falta el dato '{match[1]}'")
        return found if found is not None else missing or ""

    return PLACEHOLDER.sub(value, template)


def matches(source: InboundSource, data: dict[str, Any]) -> bool:
    return all(lookup(data, path) in accepted for path, accepted in source.when.items())


def build_ticket(source: InboundSource, data: dict[str, Any]) -> dict[str, Any]:
    title = " ".join(fill(source.title, data).split())
    description = fill(source.description, data, missing="(sin dato)")
    payload = {
        "name": title[:MAX_TITLE],
        "description_html": "".join(f"<p>{html.escape(line)}</p>" for line in description.splitlines() if line.strip()),
        "external_source": f"webhook-{source.name}",
        "external_id": fill(source.external_id, data),
    }
    if len(payload["external_id"]) > MAX_EXTERNAL_ID:
        raise ValueError("external_id es demasiado largo")
    if source.priority:
        payload["priority"] = source.priority
    return payload


def router(get_service: Callable[[], TicketService], settings: Settings) -> APIRouter:
    routes = APIRouter()
    # plane revisa los repetidos y recién después guarda: de a uno, dos avisos iguales juntos no crean dos tickets
    creating = threading.Lock()

    def receive(name: str, data: dict[str, Any]) -> dict[str, str]:
        service = get_service()
        source = next((s for s in service.config.inbound if s.name == name), None)
        if source is None:
            raise HTTPException(status_code=404, detail="esa entrada no está en config.yaml")
        if not matches(source, data):
            return {"status": "ignorado"}
        try:
            payload = build_ticket(source, data)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        try:
            with creating:
                item = service.plane.create_work_item(service.context().project_id, payload)
        except PlaneError as exc:
            if exc.status_code == 409:
                return {"status": "repetido"}
            logger.exception("Plane rejected a ticket from %s", name)
            # con un error de servidor, la mayoría de los sistemas vuelve a mandar el aviso más tarde
            raise HTTPException(status_code=502, detail="plane no aceptó el ticket") from exc
        return {"status": "creado", **service.created(item)}

    # para que otros sistemas creen tickets solos. cada uno tiene su clave en .env
    @routes.post("/webhooks/entrada/{name}")
    async def inbound(name: str, request: Request, x_webhook_key: str | None = Header(default=None)) -> dict[str, str]:
        key = settings.inbound_keys.get(name)
        # sin clave configurada no entra nadie, y la respuesta no dice qué entradas existen
        if not key or not hmac.compare_digest(key.encode(), (x_webhook_key or "").encode()):
            raise HTTPException(status_code=401, detail="clave inválida")
        try:
            data = await request.json()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="el aviso no es json") from exc
        if not isinstance(data, dict):
            raise HTTPException(status_code=400, detail="el aviso tiene que ser un objeto json")
        answer = await run_in_threadpool(receive, name, data)
        logger.info("inbound=%s -> %s", name, answer)
        return answer

    return routes
