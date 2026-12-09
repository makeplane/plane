# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""la pantalla para administrar reglas, equipos, guías y respuestas rápidas sin tocar archivos.

config.yaml sigue siendo la base. lo que se cambia acá se guarda en la base del servicio y va por encima
de esa parte del archivo; "volver a lo del archivo" borra el cambio. se aplica en el momento, sin reiniciar.
la pantalla pide la contraseña de ADMIN_PASSWORD (.env); sin esa variable no existe."""

from __future__ import annotations

import base64
import hmac
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import ValidationError

from . import layout
from .config import BridgeConfig

if TYPE_CHECKING:
    from .config import Settings
    from .service import TicketService

logger = logging.getLogger(__name__)

PAGE = Path(__file__).with_name("admin.html")
Section = Literal["rules", "teams", "guides", "quick_replies"]
SECTIONS: tuple[Section, ...] = ("rules", "teams", "guides", "quick_replies")
# lo que define a cada equipo en plane (sus etiquetas): se cambia en config.yaml y con el bootstrap
TEAM_IDENTITY = ("key", "name", "label", "color")


class AdminError(ValueError):
    """un cambio que no se puede guardar, con el motivo para mostrar en la pantalla."""


def _key(section: str) -> str:
    return f"admin:{section}"


def saved(service: TicketService) -> dict[str, Any]:
    """las partes que se cambiaron desde la pantalla."""
    found = {}
    for section in SECTIONS:
        raw = service.store.get(_key(section))
        if raw is not None:
            found[section] = json.loads(raw)
    return found


def combine(base: BridgeConfig, changes: dict[str, Any]) -> BridgeConfig:
    data = base.model_dump(mode="json", by_alias=True)
    data.update(changes)
    return BridgeConfig.model_validate(data)


def load_saved(service: TicketService) -> None:
    """al arrancar: aplica lo guardado. si config.yaml cambió y ya no encaja, se usa solo el archivo."""
    changes = saved(service)
    if not changes:
        return
    try:
        service.config = combine(service.file_config, changes)
    except ValidationError:
        logger.warning("Admin changes no longer match config.yaml; using config.yaml alone")


def _check_teams(base: BridgeConfig, teams: list[Any], emails: set[str]) -> None:
    if not isinstance(teams, list):
        raise AdminError("Los equipos tienen que ser una lista.")
    original = [{field: getattr(team, field) for field in TEAM_IDENTITY} for team in base.teams]
    sent = [{field: team.get(field) for field in TEAM_IDENTITY} for team in teams if isinstance(team, dict)]
    if sent != original:
        raise AdminError("Los equipos se crean, renombran o borran en config.yaml (tienen etiquetas en Plane).")
    for team in teams:
        for member in team.get("members") or []:
            email = str(member.get("email", "")).strip().lower() if isinstance(member, dict) else ""
            if emails and email not in emails:
                raise AdminError(f"{email or 'Una persona'} no tiene cuenta en Plane.")


def _readable(error: ValidationError) -> str:
    first = error.errors()[0]
    where = " › ".join(str(part) for part in first["loc"] if part != "__root__")
    return f"{where}: {first['msg']}" if where else first["msg"]


def save(service: TicketService, section: Section, value: Any, emails: set[str] | None = None) -> BridgeConfig:
    """revisa el cambio con las mismas reglas que config.yaml, lo guarda y lo aplica."""
    if section == "teams":
        _check_teams(service.file_config, value, emails or set())
    changes = {**saved(service), section: value}
    try:
        config = combine(service.file_config, changes)
    except ValidationError as error:
        raise AdminError(_readable(error)) from error
    service.store.set(_key(section), json.dumps(config.model_dump(mode="json", by_alias=True)[section]))
    service.config = config
    return config


def reset(service: TicketService, section: Section) -> BridgeConfig:
    """vuelve esa parte a lo que dice config.yaml."""
    service.store.delete(_key(section))
    rest = saved(service)
    try:
        service.config = combine(service.file_config, rest)
    except ValidationError:
        service.config = service.file_config
    return service.config


def snapshot(service: TicketService) -> dict[str, Any]:
    config = service.config
    data = config.model_dump(mode="json", by_alias=True)
    changed = saved(service)
    return {
        "sections": {section: data[section] for section in SECTIONS},
        "changed": [section for section in SECTIONS if section in changed],
        "options": {
            "teams": [{"value": t.key, "label": t.name} for t in config.teams],
            "categories": [{"value": c.key, "label": c.label} for c in config.categories],
            "estimates": [{"value": e.key, "label": e.name} for e in config.estimates],
            "difficulties": [{"value": d.level, "label": f"{d.level} · {d.label}"} for d in config.difficulties],
            "priorities": [
                {"value": key, "label": label}
                for key, label in [
                    ("urgent", "Urgente"),
                    ("high", "Alta"),
                    ("medium", "Media"),
                    ("low", "Baja"),
                    ("none", "Ninguna"),
                ]
            ],
        },
    }


def _authorized(request: Request, password: str) -> bool:
    header = request.headers.get("authorization", "")
    scheme, _, encoded = header.partition(" ")
    if scheme.lower() != "basic":
        return False
    try:
        _, _, given = base64.b64decode(encoded).decode().partition(":")
    except ValueError:
        return False
    return hmac.compare_digest(given.encode(), password.encode())


def router(get_service: Callable[[], TicketService], settings: Settings) -> APIRouter:
    routes = APIRouter()

    def guard(request: Request) -> TicketService:
        if not settings.admin_password:
            raise HTTPException(status_code=404)
        if not _authorized(request, settings.admin_password):
            # el navegador pide usuario y contraseña; el usuario puede ser cualquiera
            raise HTTPException(
                status_code=401, headers={"WWW-Authenticate": 'Basic realm="Administrar tickets", charset="UTF-8"'}
            )
        return get_service()

    @routes.get("/admin", response_class=HTMLResponse)
    def page(request: Request) -> str:
        service = guard(request)
        return layout.fill(PAGE.read_text(encoding="utf-8"), service, "/admin")

    @routes.get("/admin/datos")
    def data(request: Request) -> dict[str, Any]:
        return snapshot(guard(request))

    @routes.put("/admin/datos/{section}")
    def update(request: Request, section: Section, value: Annotated[Any, Body()]) -> dict[str, Any]:
        service = guard(request)
        emails = set(service.context().user_ids_by_email) if section == "teams" else set()
        try:
            save(service, section, value, emails)
        except AdminError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return snapshot(service)

    @routes.delete("/admin/datos/{section}")
    def undo(request: Request, section: Section) -> dict[str, Any]:
        service = guard(request)
        reset(service, section)
        return snapshot(service)

    return routes
