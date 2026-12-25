# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The instance admin's worker servers."""

# Django imports
from django.db.models import Count, Q

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.ai import workers
from plane.db.models import AIJob, AIWorker

from .base import BaseAPIView


def _worker(worker) -> dict:
    return {
        "id": str(worker.pk),
        "name": worker.name,
        "state": worker.state,
        "status": workers.status_of(worker),
        "slots": worker.slots,
        "running": getattr(worker, "running", 0),
        "version": worker.version,
        "builtin": worker.builtin,
        "last_seen_at": worker.last_seen_at,
        "created_at": worker.created_at,
    }


def _job(job) -> dict:
    return {
        "id": str(job.pk),
        "kind": job.kind,
        "state": job.state,
        "output": job.output,
        "error": job.error,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
    }


def _refused(message: str) -> Response:
    return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)


def _with_load():
    return AIWorker.objects.annotate(running=Count("jobs", filter=Q(jobs__state=AIJob.State.RUNNING)))


class AIWorkerEndpoint(BaseAPIView):
    def get(self, request):
        queue = AIJob.objects.aggregate(
            queued=Count("pk", filter=Q(state=AIJob.State.QUEUED)),
            running=Count("pk", filter=Q(state=AIJob.State.RUNNING)),
        )
        return Response({"workers": [_worker(worker) for worker in _with_load()], "queue": queue})

    def post(self, request):
        name = str(request.data.get("name", "")).strip()
        if not name or len(name) > 80:
            return _refused("A name of up to 80 characters is required")
        worker, token = workers.add_worker(name)
        worker.refresh_from_db()
        return Response(
            {"worker": _worker(worker), "token": token, "command": workers.join_command(token)},
            status=status.HTTP_201_CREATED,
        )


class AIWorkerDetailEndpoint(BaseAPIView):
    def patch(self, request, pk):
        worker = _with_load().filter(pk=pk).first()
        if worker is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        changed = []
        if "name" in request.data:
            name = str(request.data["name"]).strip()
            if not name or len(name) > 80:
                return _refused("A name of up to 80 characters is required")
            worker.name = name
            changed.append("name")
        if "slots" in request.data:
            slots = request.data["slots"]
            if type(slots) is not int or not 1 <= slots <= workers.MAX_SLOTS:
                return _refused(f"slots must be a number from 1 to {workers.MAX_SLOTS}")
            worker.slots = slots
            changed.append("slots")
        if "state" in request.data:
            state = request.data["state"]
            if worker.state == AIWorker.State.PENDING:
                return _refused("This server has not joined yet")
            if state not in (AIWorker.State.ACTIVE, AIWorker.State.DRAINING, AIWorker.State.DISABLED):
                return _refused("state must be active, draining or disabled")
            worker.state = state
            changed.append("state")
        # only the named columns: the hub writes last_seen_at on the same row
        if changed:
            worker.save(update_fields=changed)
        return Response(_worker(worker))

    def delete(self, request, pk):
        worker = AIWorker.objects.filter(pk=pk).first()
        if worker is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if worker.builtin and workers.status_of(worker) != "offline":
            return _refused("A connected built-in worker cannot be deleted; disable it instead")
        worker.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AIWorkerTestEndpoint(BaseAPIView):
    def post(self, request, pk):
        worker = AIWorker.objects.filter(pk=pk).first()
        if worker is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if workers.status_of(worker) != "online":
            return _refused("Only an online server can be tested")
        job = AIJob.objects.create(kind="ping", target=worker)
        job.refresh_from_db()
        return Response(_job(job), status=status.HTTP_201_CREATED)


class AIJobEndpoint(BaseAPIView):
    def get(self, request, pk):
        job = AIJob.objects.filter(pk=pk).first()
        if job is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(_job(job))
