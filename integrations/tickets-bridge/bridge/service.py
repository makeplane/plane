# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""reacciona a los webhooks de plane del proyecto de tickets."""

from __future__ import annotations

import html
import logging
import re
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from . import guidance, learning
from .assignment import OPEN_GROUPS, Candidate, count_open_by_assignee, pick_assignee, ref_id
from .config import MISSING_INFO_LABEL, AlertLabel, BridgeConfig, Difficulty, Estimate, Rule
from .keywords import find_keywords
from .notifier import ChatNotifier
from .plane_client import PlaneClient
from .store import Store, Ticket
from .triage import PRIORITY_ORDER, TriageModel, TriageResult, ticket_text, triage
from .worktime import local

logger = logging.getLogger(__name__)

# marca los tickets que crea el propio servicio, para no clasificarlos como si fueran pedidos
OWN_SOURCE = "tickets-bridge"
FORM_SOURCE = "tickets-formulario"

# cada cuánto vuelve a leer personas, etiquetas y estados: así toma los cambios sin reiniciar
CONTEXT_SECONDS = 600

# grupos de estados de los tickets que todavía nadie empezó
WAITING_GROUPS = ("backlog", "unstarted", "triage")

PRIORITY_LABELS = {"urgent": "Urgente", "high": "Alta", "medium": "Media", "low": "Baja", "none": "Sin prioridad"}


def mention(user_id: str) -> str:
    """nombra a una persona en un comentario, para que plane le avise."""
    return (
        f'<mention-component id="{user_id}" entity_identifier="{user_id}" entity_name="user_mention">'
        "</mention-component>"
    )


def _person_name(member: dict[str, Any]) -> str:
    full_name = f"{member.get('first_name') or ''} {member.get('last_name') or ''}".strip()
    return full_name or member.get("display_name") or member.get("email") or "Sin nombre"


def requester_id(item: dict[str, Any]) -> str | None:
    """quién pidió el ticket. en los del formulario, plane figura como autor a la cuenta del servicio."""
    if item.get("external_source") == FORM_SOURCE:
        found = re.search(r'entity_identifier="([0-9a-f-]{36})"', item.get("description_html") or "")
        if found:
            return found.group(1)
    return str(item["created_by"]) if item.get("created_by") else None


@dataclass
class ProjectContext:
    project_id: str
    state_groups: dict[str, str]
    label_ids: dict[str, str]  # nombre de la etiqueta (en minúsculas) -> id
    user_ids_by_email: dict[str, str]
    people: dict[str, str]  # id -> nombre, de quienes están en el proyecto


class TicketService:
    def __init__(
        self,
        config: BridgeConfig,
        plane: PlaneClient,
        notifier: ChatNotifier,
        triage_model: TriageModel | None,
        plane_web_url: str = "",
        store: Store | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.config = config
        self.plane = plane
        self.notifier = notifier
        self.triage_model = triage_model
        self.plane_web_url = plane_web_url.rstrip("/")
        self.store = store or Store()
        self.now = now
        self._context: ProjectContext | None = None
        self._context_at = 0.0
        self.learning_lock = threading.Lock()

    # -- contexto ------------------------------------------------------------------

    def context(self, refresh: bool = False) -> ProjectContext:
        if self._context is not None and not refresh and time.monotonic() - self._context_at < CONTEXT_SECONDS:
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
            people={str(m["id"]): _person_name(m) for m in self.plane.list_project_members(project_id)},
        )
        self._context_at = time.monotonic()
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
        if action in ("delete", "deleted"):
            self.store.delete_ticket(str(data["id"]))
            return "deleted"
        return "ignored"

    def on_ticket_created(self, item_id: str) -> str:
        ctx = self.context()
        item = self.plane.get_work_item(ctx.project_id, item_id)
        if item.get("external_source") == OWN_SOURCE:
            return "ignored: own ticket"
        current_labels = [ref_id(label) for label in item.get("labels") or []]
        chosen_team = self._chosen_by_author(self.config.teams, current_labels)
        chosen_category = self._chosen_by_author(self.config.categories, current_labels)
        result = triage(
            self.config_with_learned_rules(),
            item,
            self.triage_model,
            chosen_team and chosen_team.key,
            chosen_category and chosen_category.key,
        )
        team = self.config.team(result.team)
        text = ticket_text(item)
        original = self._find_duplicate(item_id, text, result.category)
        guide = guidance.find_guide(self.config.guides, text)
        solved = guidance.find_solved(
            self.config.solved_cases, self.store.tickets(), text, self._category_words(result.category), self.now()
        )
        ticket = Ticket(
            id=item_id,
            sequence_id=item.get("sequence_id"),
            name=item.get("name") or "",
            text=text,
            team=result.team,
            category=result.category,
            estimate=result.estimate,
            final_team=result.team,
            final_category=result.category,
            duplicate_of=original.id if original else None,
            created_at=self._created_at(item),
        )
        # se guarda antes de cambiar el ticket: plane avisa enseguida de nuestros propios cambios
        if not self.store.add_ticket(ticket):
            return "ignored: already triaged"

        changes: dict[str, Any] = {}

        # etiquetas: deja las que eligió el autor y agrega equipo, tipo, tiempo y dificultad
        wanted = [team.label] + ([self.config.category(result.category).label] if result.category else [])
        # si el autor ya eligió un tiempo o una dificultad, se respeta
        estimate = self._chosen_by_author(self.config.estimates, current_labels)
        if estimate is None and result.estimate:
            estimate = self.config.estimate(result.estimate)
            wanted.append(estimate.label)
        if estimate:
            self.store.update_ticket(item_id, estimate=estimate.key)
        difficulty = self._chosen_by_author(self.config.difficulties, current_labels)
        if difficulty is None and result.difficulty:
            difficulty = self.config.difficulty(result.difficulty)
            wanted.append(difficulty.label)
        questions = self._missing_info(item, text, result.category)
        if questions:
            wanted.append(MISSING_INFO_LABEL.label)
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
            work_items = self.plane.list_work_items(ctx.project_id)
            open_counts = count_open_by_assignee(work_items, ctx.state_groups)
            today = local(self.config.work_hours, self.now()).date()
            if original and self.config.duplicates and self.config.duplicates.same_assignee:
                assignee = self._assignee_of(original, work_items, open_counts)
            if assignee is None:
                assignee = pick_assignee(
                    team,
                    result.skills,
                    ctx.user_ids_by_email,
                    open_counts,
                    difficulty.level if difficulty else None,
                    today,
                )
            if assignee:
                changes["assignees"] = [assignee.user_id]

        if changes:
            self.plane.update_work_item(ctx.project_id, item_id, changes)

        final_priority = changes.get("priority", current_priority)
        if self.config.comment_on_triage:
            comment = self._triage_comment(result, team.name, estimate, difficulty, assignee, should_assign, original)
            self.plane.add_comment(ctx.project_id, item_id, comment)
        if guide or solved:
            link = self.link(solved) if solved else ""
            self.plane.add_comment(ctx.project_id, item_id, guidance.comment_html(guide, solved, link))
        if questions:
            self._ask(item, questions)

        ticket_ref = self.ticket_ref(item)
        notify_on = self.config.notifications.notify_on
        if "created" in notify_on or ("urgent" in notify_on and final_priority == "urgent"):
            people = [assignee.user_id] if assignee else [ref_id(i) for i in item.get("assignees") or []]
            who = self._names(people) or "sin asignar"
            solved_ref = self.ticket_ref({"sequence_id": solved.sequence_id}) if solved else ""
            prefix = "🚨 URGENTE " if final_priority == "urgent" else "🎫 "
            self.notify(
                people,
                f"{prefix}{ticket_ref} {item.get('name', '')}\n"
                f"Equipo: {team.name} · Prioridad: {PRIORITY_LABELS[final_priority]}"
                f"{f' · Tiempo estimado: {estimate.name}' if estimate else ''}"
                f"{f' · Dificultad: {difficulty.level}/5' if difficulty else ''} · Responsable: {who}"
                f"{f' · Parece repetido de {self.short_ref(original)}' if original else ''}"
                f"{guidance.chat_text(guide, solved, solved_ref)}",
            )
        logger.info("Triaged %s -> team=%s priority=%s source=%s", item_id, result.team, final_priority, result.source)
        return "triaged"

    def on_ticket_updated(self, data: dict[str, Any], activity: dict[str, Any]) -> str:
        field = activity.get("field")
        if field in ("labels", "label_ids"):
            return self._on_labels_changed(data)
        # así se llama cuando lo cambia una persona en la pantalla. lo que asigna este servicio llega como
        # "assignees" y ya se avisó al crear el ticket
        if field == "assignee_ids":
            return self._on_reassigned(data, activity)
        if field not in ("state", "state_id"):
            return "ignored"
        self.track_state(data)
        self.clear_alerts(data)
        if learning.on_state_changed(self, data):
            return "suggestion answered"
        if self.state_group(data) != "completed" or "completed" not in self.config.notifications.notify_on:
            return "ignored"
        requester = requester_id(data)
        text = f"✅ Resuelto: {self.ticket_ref(data)} {data.get('name', '')}"
        self.notify([requester] if requester else [], text)
        return "notified"

    def _on_reassigned(self, data: dict[str, Any], activity: dict[str, Any]) -> str:
        if "assigned" not in self.config.notifications.notify_on or data.get("external_source") == OWN_SOURCE:
            return "ignored"
        before = {str(user_id) for user_id in activity.get("old_value") or []}
        actor = str((activity.get("actor") or {}).get("id") or "")
        # quien se lo asigna a sí mismo ya lo sabe
        added = [i for i in map(str, activity.get("new_value") or []) if i not in before and i != actor]
        if not added:
            return "ignored"
        author = self._names([actor])
        self.notify(
            added,
            f"👉 Ticket para {self._names(added)}: {self.ticket_ref(data)} {data.get('name', '')}\n"
            f"Prioridad: {PRIORITY_LABELS[data.get('priority') or 'none']}{f' · Lo asignó: {author}' if author else ''}",
        )
        return "notified"

    def _on_labels_changed(self, data: dict[str, Any]) -> str:
        """anota si una persona cambió el equipo o el tipo que había puesto el servicio."""
        ticket = self.store.ticket(str(data["id"]))
        if ticket is None:
            return "ignored"
        labels = [ref_id(label) for label in data.get("labels") or []]
        final_team = self._current_option(self.config.teams, labels, ticket.team) or ticket.final_team
        final_category = self._current_option(self.config.categories, labels, ticket.category) or ticket.final_category
        if (final_team, final_category) == (ticket.final_team, ticket.final_category):
            return "ignored"
        self.store.update_ticket(ticket.id, final_team=final_team, final_category=final_category)
        logger.info("Correction on %s -> team=%s category=%s", ticket.id, final_team, final_category)
        learning.propose(self)
        return "correction saved"

    def track_state(self, item: dict[str, Any]) -> None:
        """anota cuándo se empezó y cuándo se terminó un ticket."""
        ticket = self.store.ticket(str(item["id"]))
        group = self.state_group(item)
        if ticket is None or group is None:
            return
        closed = group not in OPEN_GROUPS
        changes: dict[str, Any] = {}
        if group in ("started", "completed") and ticket.started_at is None:
            # si pasó directo a terminado no se sabe cuándo empezó, así que cuenta desde que se creó
            changes["started_at"] = self.now() if group == "started" else ticket.created_at
        if closed != ticket.closed:
            changes["closed"] = closed
        if group == "completed" and ticket.completed_at is None:
            changes["completed_at"] = self.now()
        elif group != "completed" and ticket.completed_at is not None:
            changes["completed_at"] = None
        self.store.update_ticket(ticket.id, **changes)

    # -- auxiliares ----------------------------------------------------------------

    def notify(self, people: Iterable[str], text: str) -> None:
        """le avisa a cada persona (ids) en su chat privado. si no tiene, o no hay nadie, va al chat general."""
        user_ids = self.context().user_ids_by_email
        chats = {
            user_ids.get(member.email.lower()): member.telegram_chat_id
            for team in self.config.teams
            for member in team.members
            if member.telegram_chat_id
        }
        self.notifier.send(text, [chats.get(user_id, "") for user_id in people])

    def _names(self, people: Iterable[str]) -> str:
        names = self.context().people
        return ", ".join(names[user_id] for user_id in people if user_id in names)

    def forget_missing(self, existing: set[str]) -> None:
        """da por cerrados los tickets que ya no están en el proyecto, porque se borraron o archivaron."""
        # los recién creados pueden no estar en una lista que se pidió un momento antes
        limit = self.now() - timedelta(minutes=5)
        for ticket in self.store.tickets():
            if not ticket.closed and ticket.id not in existing and ticket.created_at < limit:
                self.store.update_ticket(ticket.id, closed=True)

    def add_alert(self, item: dict[str, Any], alert: AlertLabel) -> None:
        label_id = self.context().label_ids.get(alert.label.lower())
        labels = [ref_id(label) for label in item.get("labels") or []]
        if label_id and label_id not in labels:
            self.plane.update_work_item(self.context().project_id, str(item["id"]), {"labels": [*labels, label_id]})

    def clear_alerts(self, item: dict[str, Any]) -> None:
        """saca las etiquetas de alerta cuando alguien empieza o cierra el ticket."""
        ctx = self.context()
        alerts = {ctx.label_ids.get(alert.label.lower()) for alert in self.config.alert_labels}
        if self.state_group(item) in WAITING_GROUPS or not alerts & {ref_id(i) for i in item.get("labels") or []}:
            return
        labels = [ref_id(i) for i in self.plane.get_work_item(ctx.project_id, str(item["id"])).get("labels") or []]
        kept = [label for label in labels if label not in alerts]
        if kept != labels:
            self.plane.update_work_item(ctx.project_id, str(item["id"]), {"labels": kept})

    def create_own_ticket(
        self, name: str, description_html: str, people: list[str], closed: bool = False, **fields: Any
    ) -> str:
        """crea un ticket del propio servicio y les avisa a ``people`` (ids)."""
        ctx = self.context()
        payload = {"name": name, "description_html": description_html, "external_source": OWN_SOURCE, **fields}
        done = next((state_id for state_id, group in ctx.state_groups.items() if group == "completed"), None)
        if closed and done:
            # nace terminado para no contar como trabajo pendiente
            payload["state"] = done
        item_id = str(self.plane.create_work_item(ctx.project_id, payload)["id"])
        if people:
            # en un paso aparte: plane no avisa a los responsables que ya vienen al crear el ticket
            self.plane.update_work_item(ctx.project_id, item_id, {"assignees": list(dict.fromkeys(people))})
        return item_id

    def config_with_learned_rules(self) -> BridgeConfig:
        """las reglas del yaml más las palabras aprobadas, que van primero para ganar los empates."""
        learned = [
            Rule(keywords=[s.word], **{s.field: s.target})
            for s in self.store.suggestions()
            if s.status == "approved" and learning.target_exists(self.config, s)
        ]
        if not learned:
            return self.config
        return self.config.model_copy(update={"rules": learned + self.config.rules})

    def state_group(self, item: dict[str, Any]) -> str | None:
        state = item.get("state")
        if isinstance(state, dict) and state.get("group"):
            return state["group"]
        return self.context().state_groups.get(ref_id(state))

    def _created_at(self, item: dict[str, Any]) -> datetime:
        created_at = item.get("created_at")
        return datetime.fromisoformat(created_at) if created_at else self.now()

    def _category_words(self, category: str | None) -> set[str]:
        """las palabras que definen el tipo ("no anda", "error"): no dicen de qué problema se trata."""
        return {keyword for rule in self.config.rules if rule.category == category for keyword in rule.keywords}

    def _find_duplicate(self, item_id: str, text: str, category: str | None) -> Ticket | None:
        settings = self.config.duplicates
        if settings is None or category not in settings.categories:
            return None
        ignored = self._category_words(category)
        since = self.now() - timedelta(days=settings.days)

        def score(other: Ticket) -> float:
            return guidance.ticket_similarity(text, other, ignored)

        tickets = {ticket.id: ticket for ticket in self.store.tickets()}
        candidates = [
            t
            for t in tickets.values()
            if t.id != item_id and not t.closed and t.final_category == category and t.created_at >= since
        ]
        best = max(candidates, key=score, default=None)
        if best is None or score(best) < settings.similarity:
            return None
        # si ese ya era un repetido, señala al primero de todos
        first = tickets.get(best.duplicate_of or "")
        return first if first and not first.closed else best

    def _assignee_of(
        self, original: Ticket, work_items: list[dict[str, Any]], open_counts: dict[str, int]
    ) -> Candidate | None:
        item = next((i for i in work_items if str(i["id"]) == original.id), None)
        today = local(self.config.work_hours, self.now()).date()
        emails = {
            self.context().user_ids_by_email.get(member.email.lower()): member.email
            for team in self.config.teams
            for member in team.members
            if not member.is_away(today)
        }
        for user_id in map(ref_id, (item or {}).get("assignees") or []):
            if user_id in emails:
                return Candidate(user_id, emails[user_id], open_counts.get(user_id, 0), 0)
        return None

    def _missing_info(self, item: dict[str, Any], text: str, category: str | None) -> list[str]:
        has_image = bool(re.search(r"<(img|image-component)\b", item.get("description_html") or ""))
        return [
            question.ask
            for block in self.config.missing_info
            if category in block.categories and len(text.split()) <= block.max_words
            for question in block.questions
            if not find_keywords(text, question.unless) and not (question.unless_image and has_image)
        ]

    def _ask(self, item: dict[str, Any], questions: list[str]) -> None:
        who = requester_id(item)
        greeting = f"{mention(who)} para" if who else "Para"
        asks = "".join(f"<li>{html.escape(question)}</li>" for question in questions)
        self.plane.add_comment(
            self.context().project_id,
            str(item["id"]),
            f"<p>{greeting} resolverlo más rápido, ¿podés contestar esto en un comentario?</p><ul>{asks}</ul>",
        )

    def _current_option(self, options: list[Any], labels: list[str], decided: str | None) -> str | None:
        """equipo o tipo que tiene hoy el ticket. si quedaron dos, vale el que agregó la persona."""
        label_ids = self.context().label_ids
        present = [option.key for option in options if label_ids.get(option.label.lower()) in labels]
        return next((key for key in present if key != decided), present[0] if present else None)

    def _chosen_by_author(self, options: list[Any], current_labels: list[str]) -> Any | None:
        label_ids = self.context().label_ids
        return next((o for o in options if label_ids.get(o.label.lower()) in current_labels), None)

    def ticket_ref(self, item: dict[str, Any]) -> str:
        ref = f"{self.config.project.identifier}-{item.get('sequence_id', '?')}"
        if self.plane_web_url:
            ref += f" ({self.plane_web_url}/{self.config.workspace_slug}/browse/{ref}/)"
        return ref

    def created(self, item: dict[str, Any]) -> dict[str, str]:
        """el número y el link de un ticket recién creado, para responderle a quien lo pidió."""
        ref = f"{self.config.project.identifier}-{item['sequence_id']}"
        return {"ref": ref, "url": f"{self.plane_web_url}/{self.config.workspace_slug}/browse/{ref}/"}

    def short_ref(self, ticket: Ticket) -> str:
        return f"{self.config.project.identifier}-{ticket.sequence_id}"

    def link(self, ticket: Ticket) -> str:
        """el número del ticket como link, para usar en comentarios y descripciones."""
        ref = self.short_ref(ticket)
        url = f"{self.plane_web_url}/{self.config.workspace_slug}/browse/{ref}/"
        return f'<a href="{html.escape(url)}">{ref}</a>' if self.plane_web_url else ref

    def _triage_comment(
        self,
        result: TriageResult,
        team_name: str,
        estimate: Estimate | None,
        difficulty: Difficulty | None,
        assignee: Candidate | None,
        should_assign: bool,
        original: Ticket | None,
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
            tickets = "1 ticket abierto" if assignee.open_count == 1 else f"{assignee.open_count} tickets abiertos"
            lines.append(f"<li>Asignado a: {html.escape(assignee.email)} ({tickets})</li>")
        elif should_assign:
            lines.append("<li>Sin asignar: nadie del equipo tiene lugar, nivel o está disponible para este ticket</li>")
        lines.append(f"<li>Motivo: {html.escape(result.reason)}</li>")
        if original:
            lines.append(
                f"<li>Parece el mismo problema que {self.link(original)} ({html.escape(original.name)}): "
                "revisen ese primero</li>"
            )
        lines.append("</ul><p>Si algo no corresponde, cambialo a mano: el sistema no lo vuelve a clasificar.</p>")
        return "".join(lines)
