# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The one way Django calls a model: a job for a worker.

The job row is written outside any transaction of the caller, so the hub sees it at once.
What was sent and received is removed as soon as it has been read."""

# Python imports
import json
import time

# Django imports
from django.utils import timezone

# Module imports
from plane.ai import access, quota, workers
from plane.billing.services.entitlements import resolve_workspace_plan
from plane.db.models import AIJob, AIModel, AIWorker

ROLES = ("default", "small")
POLL_SECONDS = 0.05


class AIError(Exception):
    """A call that no configured model could answer. The text is safe to show the instance admin."""


class ModelNotAllowed(AIError):
    """The model asked for is not one this person may use."""


class AIBusy(AIError):
    """The call was not queued because the platform is full."""


def models_for(role: str, workspace=None, user=None) -> list:
    """The models open here, in the role's fallback order.

    The ranks only say what to try first. When none of the ranked models is open, the others serve."""
    rank = f"{role}_rank"
    models = list(access.available(workspace, user))
    ranked = sorted((m for m in models if getattr(m, rank) is not None), key=lambda m: getattr(m, rank))
    return ranked or models


def is_configured() -> bool:
    return access.offered().exists()


def _a_worker_is_online() -> bool:
    return any(workers.status_of(worker) == "online" for worker in AIWorker.objects.filter(state=AIWorker.State.ACTIVE))


def _estimate(body: dict) -> int:
    """A generous guess of the input tokens: a token is about three bytes of English or Persian."""
    text = json.dumps([body["messages"], body.get("tools")], ensure_ascii=False)
    return len(text.encode()) // 3 + 1


def _account(reservation, response: dict) -> None:
    """A service that does not say what it used is charged the reservation."""
    used = response.get("usage") if isinstance(response, dict) else None
    if not isinstance(used, dict):
        return
    spent_in, spent_out = used.get("prompt_tokens"), used.get("completion_tokens")
    if spent_in is None or spent_out is None:
        spent_in, spent_out = used.get("total_tokens"), 0
    if isinstance(spent_in, int) and isinstance(spent_out, int) and spent_in >= 0 and spent_out >= 0:
        quota.settle(reservation, spent_in, spent_out)


def _refuses_to_queue(model: AIModel) -> bool:
    """Under the "reject" congestion policy: whether every place that could run the call is taken."""
    if quota.quota_settings().congestion_policy != "reject":
        return False
    slots = sum(
        worker.slots
        for worker in AIWorker.objects.filter(state=AIWorker.State.ACTIVE)
        if workers.status_of(worker) == "online"
    )
    waiting = AIJob.objects.filter(state__in=[AIJob.State.QUEUED, AIJob.State.RUNNING])
    return waiting.count() >= slots or waiting.filter(provider=model.provider).count() >= model.provider.max_concurrency


def call(
    model: AIModel,
    messages: list,
    *,
    tools: list | None = None,
    max_tokens=None,
    timeout=110,
    workspace=None,
    user=None,
    background=False,
) -> dict:
    """One model, no fallback. Returns the service's chat completion response.

    With a ``workspace`` the call is counted against its quota and may raise ``quota.QuotaExceeded``.
    Without one (the instance admin trying a model) nothing is counted."""
    if not _a_worker_is_online():
        raise AIError("No AI worker is online")
    body = {
        "model": model.model_id,
        "messages": messages,
        "max_tokens": min(max_tokens or model.max_output, model.max_output),
    }
    if tools:
        body["tools"] = tools
    reservation = quota.reserve(workspace, user, _estimate(body) + body["max_tokens"], model) if workspace else None
    priority = 0
    if workspace:
        plan = resolve_workspace_plan(workspace)
        priority = plan.tier_rank if plan else 0
        if _refuses_to_queue(model):
            quota.release(reservation)
            raise AIBusy("The platform is busy. Try again in a moment.")
    job = AIJob.objects.create(
        kind="chat",
        provider=model.provider,
        payload={"body": body},
        workspace=workspace,
        priority=priority,
        background=background,
    )
    until = time.monotonic() + timeout
    try:
        while time.monotonic() < until:
            state, output, error = AIJob.objects.values_list("state", "output", "error").get(pk=job.pk)
            if state == AIJob.State.DONE:
                if reservation:
                    _account(reservation, output)
                return output
            if state == AIJob.State.FAILED:
                if reservation:
                    quota.release(reservation)
                raise AIError(error or "The model call failed")
            time.sleep(POLL_SECONDS)
        gave_up = {"state": AIJob.State.FAILED, "error": "timed out", "finished_at": timezone.now()}
        # a job no worker took used nothing; a running one may have, so its reservation stands
        if AIJob.objects.filter(pk=job.pk, state="queued").update(**gave_up) and reservation:
            quota.release(reservation)
        AIJob.objects.filter(pk=job.pk, state="running").update(**gave_up)
        raise AIError("The model did not answer in time")
    finally:
        AIJob.objects.filter(pk=job.pk).update(payload={}, output=None)


def complete(role: str, messages: list, *, model=None, **options) -> dict:
    """The chosen model, or else the first of the role's models that answers.

    Either way only a model open to the caller is used."""
    workspace, user = options.get("workspace"), options.get("user")
    if model is not None:
        chosen = access.pick(workspace, user, model)
        if chosen is None:
            raise ModelNotAllowed("This model is not available to you")
        candidates = [chosen]
    else:
        candidates = models_for(role, workspace, user)
    if not candidates:
        raise AIError("No model is available")
    failures = []
    for candidate in candidates:
        if options.get("tools") and not candidate.supports_tools:
            continue
        try:
            response = call(candidate, messages, **options)
            if isinstance(response, dict):
                response["answered_by"] = {"label": access.label_of(candidate), "context": candidate.context_length}
            return response
        except AIBusy:
            raise
        except AIError as error:
            failures.append(f"{candidate.model_id}: {error}")
    raise AIError("; ".join(failures) or "No available model supports tools")


def text_of(response: dict) -> str:
    try:
        return response["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as error:
        raise AIError("The service answered in an unknown form") from error
