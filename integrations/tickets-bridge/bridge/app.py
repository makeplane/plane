# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""entrada http: recibe los webhooks de plane y se los pasa al servicio."""

from __future__ import annotations

import json
import logging
import os
import threading
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request

from . import (
    admin,
    backgrounds,
    board,
    covers,
    dashboard,
    feedback,
    form,
    home,
    inbound,
    jobs,
    layout,
    quick_replies,
    solution,
    telegram,
)
from .config import Settings, load_config
from .notifier import ChatNotifier
from .plane_client import PlaneClient
from .service import TicketService
from .signature import verify_signature
from .store import Store
from .triage import ClaudeTriageModel

logger = logging.getLogger("bridge")

# el puerto donde escucha este servicio, en docker-compose.yml y en el Dockerfile
PORT = 8090


def _ai_available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def bridge_url_from(plane_web_url: str) -> str:
    """este servicio está en la misma máquina que plane, en el puerto 8090."""
    parts = urlsplit(plane_web_url)
    if not parts.hostname:
        return ""
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    return f"{parts.scheme}://{host}:{PORT}"


# arma todo al arrancar: lee config.yaml, se conecta a plane y prepara los avisos
def build_service(settings: Settings) -> TicketService:
    config = load_config(settings.config_path)
    plane = PlaneClient(
        settings.plane_base_url, settings.plane_api_key, config.workspace_slug, upload_url=settings.plane_upload_url
    )
    notifier = ChatNotifier.from_settings(config, settings)
    if notifier.kind != "none" and not notifier.enabled:
        logger.warning("Chat notifications are on in config but their credentials are missing in .env")
    model = ClaudeTriageModel(config.ai.model, config.ai.effort) if config.ai.enabled and _ai_available() else None
    if config.ai.enabled and model is None:
        logger.warning("AI triage enabled in config but no Anthropic credentials found; using rules only")
    plane_web_url = os.environ.get("PLANE_WEB_URL", settings.plane_base_url)
    service = TicketService(
        config,
        plane,
        notifier,
        model,
        plane_web_url=plane_web_url,
        store=Store(settings.db_path),
        bridge_web_url=os.environ.get("BRIDGE_WEB_URL") or bridge_url_from(plane_web_url),
        # la clave del webhook ya es secreta y existe en todas las instalaciones
        link_secret=settings.webhook_secret,
    )
    admin.load_saved(service)
    return service


def create_app(service: TicketService | None = None, settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    state: dict[str, TicketService] = {}
    building = threading.Lock()

    def get_service() -> TicketService:
        with building:
            if "service" not in state:
                state["service"] = service or build_service(settings)
            return state["service"]

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        stop = threading.Event()
        threading.Thread(target=jobs.run_forever, args=(get_service, stop), daemon=True).start()
        if settings.telegram_bot_token:
            bot = (get_service, settings.telegram_bot_token, stop)
            threading.Thread(target=telegram.run_forever, args=bot, daemon=True).start()
        yield
        stop.set()

    # sin las páginas de documentación: este puerto lo ve toda la oficina
    app = FastAPI(title="Tickets bridge", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(form.router(get_service))
    app.include_router(dashboard.router(get_service))
    app.include_router(inbound.router(get_service, settings))
    app.include_router(quick_replies.router(get_service))
    app.include_router(feedback.router(get_service))
    app.include_router(home.router(get_service))
    app.include_router(board.router(get_service))
    app.include_router(admin.router(get_service, settings))
    app.include_router(solution.router(get_service, settings))
    app.include_router(covers.router(get_service, settings))
    app.include_router(backgrounds.router(get_service, settings))
    layout.mount(app)

    def process(payload: dict) -> None:
        try:
            outcome = get_service().handle_event(payload)
            logger.info("event=%s action=%s -> %s", payload.get("event"), payload.get("action"), outcome)
        except Exception:
            logger.exception("Failed to process webhook event")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    # por acá entran los avisos de plane: ticket creado o cambiado y comentarios nuevos
    @app.post("/webhooks/plane")
    async def plane_webhook(
        request: Request,
        background: BackgroundTasks,
        x_plane_signature: str | None = Header(default=None),
    ) -> dict[str, str]:
        raw = await request.body()
        if not verify_signature(settings.webhook_secret, raw, x_plane_signature):
            raise HTTPException(status_code=401, detail="invalid signature")
        try:
            payload = json.loads(raw)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="invalid json") from exc
        # responde enseguida: plane corta a los 30 segundos y la consulta a la ia puede tardar
        background.add_task(process, payload)
        return {"status": "accepted"}

    return app


logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
# httpx anota la dirección completa de cada pedido, y la de los chats tiene la clave adentro
logging.getLogger("httpx").setLevel(logging.WARNING)
