# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""la pantalla para administrar reglas, equipos, guías, respuestas rápidas y tipos de pedido sin tocar archivos.

config.yaml sigue siendo la base. lo que se cambia acá se guarda en la base del servicio y va por encima
de esa parte del archivo; "volver a lo del archivo" borra el cambio. se aplica en el momento, sin reiniciar.
la pantalla pide la contraseña de ADMIN_PASSWORD (.env); sin esa variable no existe."""

from __future__ import annotations

import base64
import hmac
import json
import logging
import re
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import ValidationError

from . import layout
from .bootstrap import bootstrap
from .config import BridgeConfig
from .plane_client import PlaneError

if TYPE_CHECKING:
    from .config import Settings
    from .service import TicketService

logger = logging.getLogger(__name__)

PAGE = Path(__file__).with_name("admin.html")
Section = Literal["rules", "teams", "guides", "quick_replies", "request_types"]
SECTIONS: tuple[Section, ...] = ("rules", "teams", "guides", "quick_replies", "request_types")
# dónde está cada parte dentro de config.yaml
PATHS: dict[str, tuple[str, ...]] = {section: (section,) for section in SECTIONS} | {
    "request_types": ("form", "request_types")
}
# la etiqueta de plane que marca a qué equipo va un ticket; el tablero pinta la tarjeta con su color
TEAM_LABEL = "Equipo: {name}"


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


def _read(data: dict[str, Any], section: str) -> Any:
    for key in PATHS[section]:
        data = data.get(key) or {}
    return data or []


def _write(data: dict[str, Any], section: str, value: Any) -> None:
    *parents, last = PATHS[section]
    for key in parents:
        # sin formulario en config.yaml, cargar tipos de pedido acá lo prende
        data[key] = data.get(key) or {}
        data = data[key]
    data[last] = value


def combine(base: BridgeConfig, changes: dict[str, Any]) -> BridgeConfig:
    data = base.model_dump(mode="json", by_alias=True)
    for section, value in changes.items():
        _write(data, section, value)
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


def _slug(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-") or "equipo"


def _prepare_teams(current: BridgeConfig, teams: Any, emails: set[str]) -> list[dict[str, Any]]:
    """completa la clave y la etiqueta de cada equipo: los nuevos vienen sin clave y la etiqueta sigue al nombre."""
    if not isinstance(teams, list) or not all(isinstance(team, dict) for team in teams):
        raise AdminError("Los equipos tienen que ser una lista.")
    before = {team.key: team for team in current.teams}
    used = {str(team.get("key") or "") for team in teams}
    prepared = []
    for team in teams:
        name = str(team.get("name") or "").strip()
        if not name:
            raise AdminError("Cada equipo necesita un nombre.")
        key = str(team.get("key") or "")
        if not key:
            key, number = _slug(name), 2
            while key in used:
                key, number = f"{_slug(name)}-{number}", number + 1
            used.add(key)
        previous = before.get(key)
        # si el nombre no cambió se deja la etiqueta como está, aunque en config.yaml tenga otro formato
        label = previous.label if previous and previous.name == name else TEAM_LABEL.format(name=name)
        prepared.append({**team, "key": key, "name": name, "label": label})
    labels = [team["label"].lower() for team in prepared]
    if len(labels) != len(set(labels)):
        raise AdminError("Hay dos equipos con el mismo nombre.")
    for team in prepared:
        for member in team.get("members") or []:
            email = str(member.get("email", "")).strip().lower() if isinstance(member, dict) else ""
            if emails and email not in emails:
                raise AdminError(f"{email or 'Una persona'} no tiene cuenta en Plane.")
    return prepared


def _sync_teams(service: TicketService, before: BridgeConfig, after: BridgeConfig) -> None:
    """lleva los equipos a plane: renombra o recolorea la etiqueta de los que cambiaron (los tickets que ya la
    tienen la siguen teniendo), crea la de los nuevos y suma al proyecto a las personas. la de un equipo borrado
    queda en plane, para no perder a qué equipo fueron los tickets viejos."""
    project_id = service.context().project_id
    in_plane = {str(label["name"]).lower(): label for label in service.plane.list_labels(project_id)}
    old = {team.key: team for team in before.teams}
    renames = []
    for team in after.teams:
        previous = old.get(team.key)
        if previous is None or (previous.label, previous.color) == (team.label, team.color):
            continue
        label = in_plane.get(previous.label.lower())
        if label is None:
            continue  # nunca se creó en plane: el bootstrap de abajo la crea con el nombre nuevo
        taken = in_plane.get(team.label.lower())
        if taken is not None and taken["id"] != label["id"]:
            raise AdminError(f'Ya hay una etiqueta "{team.label}" en Plane: elegí otro nombre.')
        renames.append((str(label["id"]), team))
    try:
        for label_id, team in renames:
            payload = {"name": team.label, "color": team.color, "description": f"Equipo {team.name}"}
            service.plane.update_label(project_id, label_id, payload)
        bootstrap(after, service.plane, log=logger.info)
    except PlaneError as error:
        raise AdminError("Plane no aceptó el cambio de los equipos. Probá de nuevo en un rato.") from error
    finally:
        service.context(refresh=True)


def _readable(error: ValidationError) -> str:
    first = error.errors()[0]
    where = " › ".join(str(part) for part in first["loc"] if part != "__root__")
    return f"{where}: {first['msg']}" if where else first["msg"]


def save(service: TicketService, section: Section, value: Any, emails: set[str] | None = None) -> BridgeConfig:
    """revisa el cambio con las mismas reglas que config.yaml, lo guarda y lo aplica."""
    if section == "teams":
        value = _prepare_teams(service.config, value, emails or set())
    changes = {**saved(service), section: value}
    try:
        config = combine(service.file_config, changes)
    except ValidationError as error:
        raise AdminError(_readable(error)) from error
    if section == "teams":
        _sync_teams(service, service.config, config)
    service.store.set(_key(section), json.dumps(_read(config.model_dump(mode="json", by_alias=True), section)))
    service.config = config
    return config


def reset(service: TicketService, section: Section) -> BridgeConfig:
    """vuelve esa parte a lo que dice config.yaml."""
    rest = {key: value for key, value in saved(service).items() if key != section}
    try:
        config = combine(service.file_config, rest)
    except ValidationError:
        config = service.file_config
    if section == "teams":
        # si se renombró un equipo acá, su etiqueta de plane vuelve al nombre del archivo
        _sync_teams(service, service.config, config)
    service.store.delete(_key(section))
    service.config = config
    return config


def snapshot(service: TicketService) -> dict[str, Any]:
    config = service.config
    data = config.model_dump(mode="json", by_alias=True)
    changed = saved(service)
    return {
        "sections": {section: _read(data, section) for section in SECTIONS},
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
        try:
            reset(service, section)
        except AdminError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return snapshot(service)

    return routes
