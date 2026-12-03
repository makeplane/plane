# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""reacciona a los webhooks de plane del proyecto de tickets."""

from __future__ import annotations

import html
import logging
from dataclasses import dataclass
from typing import Any

from .assignment import Candidate, count_open_by_assignee, pick_assignee
from .config import BridgeConfig, Difficulty, Estimate
from .notifier import ChatNotifier
from .plane_client import PlaneClient
from .triage import PRIORITY_ORDER, TriageModel, TriageResult, triage

logger = logging.getLogger(__name__)

PRIORITY_LABELS = {"urgent": "Urgente", "high": "Alta", "medium": "Media", "low": "Baja", "none": "Sin prioridad"}


@dataclass
class ProjectContext:
    project_id: str
    state_groups: dict[str, str]
    label_ids: dict[str, str]  # nombre de la etiqueta (en minúsculas) -> id
    user_ids_by_email: dict[str, str]


class TicketService:
    def __init__(
        self,
        config: BridgeConfig,
        plane: PlaneClient,
        notifier: ChatNotifier,
        triage_model: TriageModel | None,
        plane_web_url: str = "",
    ):
        self.config = config
        self.plane = plane
        self.notifier = notifier
        self.triage_model = triage_model
        self.plane_web_url = plane_web_url.rstrip("/")
        self._context: ProjectContext | None = None

    # -- contexto ------------------------------------------------------------------

    def context(self, refresh: bool = False) -> ProjectContext:
        if self._context is not None and not refresh:
            return self._context
        identifier = self.config.project.identifier.upper()
        project = next(
            (p for p in self.plane.list_projects() if str(p.get("identifier", "")).upper() == identifier), None
        )
        if project is None:
            raise RuntimeError(f"Project '{identifier}' not found. Run the bootstrap command first.")
        project_id = str(project["id"])
        self._context = ProjectContext(
            project_id=project_id,
            state_groups={str(s["id"]): s["group"] for s in self.plane.list_states(project_id)},
            label_ids={l["name"].lower(): str(l["id"]) for l in self.plane.list_labels(project_id)},
            user_ids_by_email={
                str(m.get("email", "")).lower(): str(m["id"]) for m in self.plane.list_members() if m.get("email")
            },
        )
        return self._context

    # -- eventos -------------------------------------------------------------------

    def handle_event(self, payload: dict[str, Any]) -> str:
        event = payload.get("event")
        action = payload.get("action")
        data = payload.get("data") or {}
        if event != "issue":
            return "ignored"
        ctx = self.context()
        if str(data.get("project") or data.get("project_id")) != ctx.project_id:
            return "ignored: other project"
        if action in ("create", "created"):
            return self.on_ticket_created(str(data["id"]))
        if action in ("update", "updated"):
            return self.on_ticket_updated(data, payload.get("activity") or {})
        return "ignored"

    def on_ticket_created(self, item_id: str) -> str:
        ctx = self.context()
        item = self.plane.get_work_item(ctx.project_id, item_id)
        result = triage(self.config, item, self.triage_model)
        team = self.config.team(result.team)

        changes: dict[str, Any] = {}

        # etiquetas: deja las que eligió el autor y agrega equipo, tipo, tiempo y dificultad
        current_labels = [str(l) for l in item.get("labels") or []]
        wanted = [team.label] + ([self.config.category(result.category).label] if result.category else [])
        # si el autor ya eligió un tiempo o una dificultad, se respeta
        estimate = self._chosen_by_author(self.config.estimates, current_labels)
        if estimate is None and result.estimate:
            estimate = self.config.estimate(result.estimate)
            wanted.append(estimate.label)
        difficulty = self._chosen_by_author(self.config.difficulties, current_labels)
        if difficulty is None and result.difficulty:
            difficulty = self.config.difficulty(result.difficulty)
            wanted.append(difficulty.label)
        new_labels = [ctx.label_ids[name.lower()] for name in wanted if name.lower() in ctx.label_ids]
        merged = list(dict.fromkeys(current_labels + new_labels))
        if merged != current_labels:
            changes["labels"] = merged

        # prioridad: solo la sube, nunca baja la que puso el autor
        current_priority = item.get("priority") or "none"
        if PRIORITY_ORDER[result.priority] > PRIORITY_ORDER.get(current_priority, 0):
            changes["priority"] = result.priority

        # responsable: solo si nadie lo asignó a mano
        assignee = None
        should_assign = self.config.auto_assign and not item.get("assignees")
        if should_assign:
            open_counts = count_open_by_assignee(self.plane.list_work_items(ctx.project_id), ctx.state_groups)
            assignee = pick_assignee(
                team, result.skills, ctx.user_ids_by_email, open_counts, difficulty.level if difficulty else None
            )
            if assignee:
                changes["assignees"] = [assignee.user_id]

        if changes:
            self.plane.update_work_item(ctx.project_id, item_id, changes)

        final_priority = changes.get("priority", current_priority)
        if self.config.comment_on_triage:
            comment = self._triage_comment(result, team.name, estimate, difficulty, assignee, should_assign)
            self.plane.add_comment(ctx.project_id, item_id, comment)

        ticket_ref = self._ticket_ref(item)
        notify_on = self.config.notifications.notify_on
        if "created" in notify_on or ("urgent" in notify_on and final_priority == "urgent"):
            who = assignee.email if assignee else "sin asignar"
            prefix = "🚨 URGENTE " if final_priority == "urgent" else "🎫 "
            self.notifier.send(
                f"{prefix}{ticket_ref} {item.get('name', '')}\n"
                f"Equipo: {team.name} · Prioridad: {PRIORITY_LABELS[final_priority]}"
                f"{f' · Tiempo estimado: {estimate.name}' if estimate else ''}"
                f"{f' · Dificultad: {difficulty.level}/5' if difficulty else ''} · Responsable: {who}"
            )
        logger.info("Triaged %s -> team=%s priority=%s source=%s", item_id, result.team, final_priority, result.source)
        return "triaged"

    def on_ticket_updated(self, data: dict[str, Any], activity: dict[str, Any]) -> str:
        if activity.get("field") not in ("state", "state_id"):
            return "ignored"
        state = data.get("state")
        group = state.get("group") if isinstance(state, dict) else self.context().state_groups.get(str(state))
        if group != "completed" or "completed" not in self.config.notifications.notify_on:
            return "ignored"
        self.notifier.send(f"✅ Resuelto: {self._ticket_ref(data)} {data.get('name', '')}")
        return "notified"

    # -- auxiliares ----------------------------------------------------------------

    def _chosen_by_author(self, options: list[Any], current_labels: list[str]) -> Any | None:
        label_ids = self.context().label_ids
        return next((o for o in options if label_ids.get(o.label.lower()) in current_labels), None)

    def _ticket_ref(self, item: dict[str, Any]) -> str:
        ref = f"{self.config.project.identifier}-{item.get('sequence_id', '?')}"
        if self.plane_web_url:
            ref += f" ({self.plane_web_url}/{self.config.workspace_slug}/browse/{ref}/)"
        return ref

    @staticmethod
    def _triage_comment(
        result: TriageResult,
        team_name: str,
        estimate: Estimate | None,
        difficulty: Difficulty | None,
        assignee: Candidate | None,
        should_assign: bool,
    ) -> str:
        origin = "agente de IA" if result.source == "ai" else "reglas automáticas"
        lines = [
            f"<p><strong>Triage automático</strong> ({origin})</p>",
            "<ul>",
            f"<li>Equipo: {html.escape(team_name)}</li>",
            f"<li>Prioridad sugerida: {PRIORITY_LABELS[result.priority]}</li>",
        ]
        if estimate:
            lines.append(f"<li>Tiempo estimado: {html.escape(estimate.name)}</li>")
        if difficulty:
            lines.append(f"<li>Dificultad: {difficulty.level} de 5</li>")
        if result.skills:
            lines.append(f"<li>Habilidades buscadas: {html.escape(', '.join(result.skills))}</li>")
        if assignee:
            lines.append(f"<li>Asignado a: {html.escape(assignee.email)} ({assignee.open_count} tickets abiertos)</li>")
        elif should_assign:
            lines.append("<li>Sin asignar: nadie del equipo tiene lugar o nivel para este ticket</li>")
        lines.append(f"<li>Motivo: {html.escape(result.reason)}</li>")
        lines.append("</ul><p>Si algo no corresponde, cambialo a mano: el sistema no vuelve a tocar este ticket.</p>")
        return "".join(lines)
