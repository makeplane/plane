# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""HTTP entry point: receives Plane webhooks and hands them to the service."""

from __future__ import annotations

import json
import logging
import os

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request

from .config import Settings, load_config
from .notifier import ChatNotifier
from .plane_client import PlaneClient
from .service import TicketService
from .signature import verify_signature
from .triage import ClaudeTriageModel

logger = logging.getLogger("bridge")


def _ai_available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def build_service(settings: Settings) -> TicketService:
    config = load_config(settings.config_path)
    plane = PlaneClient(settings.plane_base_url, settings.plane_api_key, config.workspace_slug)
    notifier = ChatNotifier(config.notifications.kind, settings.chat_webhook_url)
    model = ClaudeTriageModel(config.ai.model, config.ai.effort) if config.ai.enabled and _ai_available() else None
    if config.ai.enabled and model is None:
        logger.warning("AI triage enabled in config but no Anthropic credentials found; using rules only")
    return TicketService(
        config, plane, notifier, model, plane_web_url=os.environ.get("PLANE_WEB_URL", settings.plane_base_url)
    )


def create_app(service: TicketService | None = None, settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title="Tickets bridge")
    state: dict[str, TicketService] = {}

    def get_service() -> TicketService:
        if "service" not in state:
            state["service"] = service or build_service(settings)
        return state["service"]

    def process(payload: dict) -> None:
        try:
            outcome = get_service().handle_event(payload)
            logger.info("event=%s action=%s -> %s", payload.get("event"), payload.get("action"), outcome)
        except Exception:
            logger.exception("Failed to process webhook event")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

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
        # Answer right away; Plane gives up after 30 seconds and the AI call may take a while.
        background.add_task(process, payload)
        return {"status": "accepted"}

    return app


logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
