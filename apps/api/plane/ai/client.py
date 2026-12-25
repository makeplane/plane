# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The one way Django calls a model: a job for a worker.

The job row is written outside any transaction of the caller, so the hub sees it at once.
What was sent and received is removed as soon as it has been read."""

# Python imports
import time

# Django imports
from django.utils import timezone

# Module imports
from plane.ai import workers
from plane.db.models import AIJob, AIModel, AIWorker

ROLES = ("default", "small")
POLL_SECONDS = 0.05


class AIError(Exception):
    """A call that no configured model could answer. The text is safe to show the instance admin."""


def models_for(role: str):
    """The role's models in fallback order."""
    rank = f"{role}_rank"
    return (
        AIModel.objects.filter(enabled=True, provider__enabled=True, **{f"{rank}__isnull": False})
        .select_related("provider")
        .order_by(rank, "created_at")
    )


def is_configured() -> bool:
    return models_for("default").exists()


def _a_worker_is_online() -> bool:
    return any(workers.status_of(worker) == "online" for worker in AIWorker.objects.filter(state=AIWorker.State.ACTIVE))


def call(model: AIModel, messages: list, *, tools: list | None = None, max_tokens=None, timeout=110) -> dict:
    """One model, no fallback. Returns the service's chat completion response."""
    if not _a_worker_is_online():
        raise AIError("No AI worker is online")
    body = {
        "model": model.model_id,
        "messages": messages,
        "max_tokens": min(max_tokens or model.max_output, model.max_output),
    }
    if tools:
        body["tools"] = tools
    job = AIJob.objects.create(kind="chat", provider=model.provider, payload={"body": body})
    until = time.monotonic() + timeout
    try:
        while time.monotonic() < until:
            state, output, error = AIJob.objects.values_list("state", "output", "error").get(pk=job.pk)
            if state == AIJob.State.DONE:
                return output
            if state == AIJob.State.FAILED:
                raise AIError(error or "The model call failed")
            time.sleep(POLL_SECONDS)
        AIJob.objects.filter(pk=job.pk, state__in=["queued", "running"]).update(
            state=AIJob.State.FAILED, error="timed out", finished_at=timezone.now()
        )
        raise AIError("The model did not answer in time")
    finally:
        AIJob.objects.filter(pk=job.pk).update(payload={}, output=None)


def complete(role: str, messages: list, **options) -> dict:
    """The role's first model that answers."""
    candidates = list(models_for(role))
    if not candidates:
        raise AIError(f"No model is set for the {role} role")
    failures = []
    for model in candidates:
        if options.get("tools") and not model.supports_tools:
            continue
        try:
            return call(model, messages, **options)
        except AIError as error:
            failures.append(f"{model.model_id}: {error}")
    raise AIError("; ".join(failures) or "No model of this role supports tools")


def text_of(response: dict) -> str:
    try:
        return response["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as error:
        raise AIError("The service answered in an unknown form") from error
