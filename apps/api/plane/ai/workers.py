# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Adding a worker server and describing its state. The hub does the talking."""

# Python imports
import hashlib
import secrets
from datetime import timedelta

# Django imports
from django.conf import settings
from django.utils import timezone

# Module imports
from plane.db.models import AIWorker

# The version of apps/ai-hub/proto/worker.proto this release speaks.
PROTOCOL = 1
ONLINE_WINDOW = timedelta(seconds=15)
TOKEN_TTL = timedelta(minutes=15)
MAX_SLOTS = 64


def add_worker(name: str) -> tuple[AIWorker, str]:
    """A waiting server and the one-time token it joins with. Only the hash is kept."""
    token = secrets.token_urlsafe(32)
    worker = AIWorker.objects.create(
        name=name,
        join_token_hash=hashlib.sha256(token.encode()).hexdigest(),
        join_expires_at=timezone.now() + TOKEN_TTL,
    )
    return worker, token


def join_command(token: str) -> str:
    """What the admin pastes on the new server."""
    return (
        "docker run -d --name projia-ai-worker --restart always --no-healthcheck "
        "-v projia-ai-worker:/data "
        f"-e HUB_URL={settings.AI_HUB_PUBLIC_URL} -e JOIN_TOKEN={token} "
        f"{settings.AI_WORKER_IMAGE} ai-worker"
    )


def status_of(worker: AIWorker) -> str:
    now = timezone.now()
    if worker.state == AIWorker.State.PENDING:
        expired = worker.join_expires_at is not None and worker.join_expires_at < now
        return "expired" if expired else "waiting"
    if worker.state == AIWorker.State.DISABLED:
        return "disabled"
    if worker.last_seen_at is None or now - worker.last_seen_at > ONLINE_WINDOW:
        return "offline"
    if worker.protocol_version != PROTOCOL:
        return "outdated"
    return "draining" if worker.state == AIWorker.State.DRAINING else "online"
