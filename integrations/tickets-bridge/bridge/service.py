# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""reacciona a los webhooks de plane del proyecto de tickets."""

from __future__ import annotations

import hashlib
import hmac
import html
import json
import logging
import re
import threading
import time
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from . import guidance, learning
from .assignment import OPEN_GROUPS, Candidate, count_open_by_assignee, pick_assignee, ref_id
from .config import (
    MISSING_INFO_LABEL,
    STUCK_LABEL,
    WAITING_LABEL,
    AlertLabel,
    BridgeConfig,
    Difficulty,
    Estimate,
    Guide,
    Member,
    Rule,
)
from .keywords import find_keywords, normalize
from .notifier import Button, ChatNotifier
from .plane_client import PlaneClient, PlaneError
from .store import Store, Ticket
from .telegram import confirm_buttons, ticket_buttons
from .triage import (
    FORM_SIGNATURE,
    PRIORITY_ORDER,
    TELEGRAM_SIGNATURE,
    TriageModel,
    TriageResult,
    ticket_text,
    triage,
)
from .worktime import local

logger = logging.getLogger(__name__)

# marca los tickets y comentarios del propio servicio, para no tratarlos como si los hubiera escrito una persona
OWN_SOURCE = "tickets-bridge"
FORM_SOURCE = "tickets-formulario"
TELEGRAM_SOURCE = "tickets-telegram"
RECURRING_SOURCE = "tickets-recurrentes"
# de dónde vienen los pedidos que carga el servicio en nombre de alguien, y cómo se firman
SIGNATURES = {FORM_SOURCE: FORM_SIGNATURE, TELEGRAM_SOURCE: TELEGRAM_SIGNATURE}

# se agrega a la firma: los archivos se suben después de crear el ticket, cuando ya se lo está clasificando
WITH_FILES = ", con archivos adjuntos"

# para que un comentario larguísimo no tape el chat
MAX_COMMENT = 1000

# cuántos tickets parecidos se muestran antes de crear uno nuevo
MAX_SIMILAR = 3

# lo que ocupa una foto en el comentario: se ve entera y con un clic se agranda
IMAGE_WIDTH = "60%"

# cada cuánto vuelve a leer personas, etiquetas y estados: así toma los cambios sin reiniciar
CONTEXT_SECONDS = 600

# grupos de estados de los tickets que todavía nadie empezó
WAITING_GROUPS = ("backlog", "unstarted", "triage")
# cómo se le dice a quien pidió algo en qué está su pedido
REQUEST_STATUS = {"started": "En curso", "completed": "Resuelto", "cancelled": "Cancelado"}
# en mis pedidos: los cerrados se muestran unos días, y en total no más que esto
CLOSED_REQUEST_DAYS = 30
MAX_REQUESTS = 30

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


def images_html(asset_ids: Iterable[str]) -> str:
    """las fotos ya subidas, como las muestra el editor de plane. también quedan en los adjuntos para bajarlas."""
    return "".join(
        f'<image-component src="{html.escape(asset_id)}" id="{uuid.uuid4()}" width="{IMAGE_WIDTH}" '
        'status="uploaded"></image-component>'
        for asset_id in asset_ids
    )


def paragraphs(text: str) -> str:
    return "".join(f"<p>{html.escape(line)}</p>" for line in text.splitlines() if line.strip())


def requester_id(item: dict[str, Any]) -> str | None:
    """quién pidió el ticket. en los del formulario y telegram, plane pone como autor a la cuenta del servicio."""
    if item.get("external_source") in SIGNATURES:
        found = re.search(r'entity_identifier="([0-9a-f-]{36})"', item.get("description_html") or "")
        if found:
            return found.group(1)
    # lo creó otro sistema o el calendario: no hay una persona esperando
    if str(item.get("external_source") or "").startswith(("webhook-", RECURRING_SOURCE)):
        return None
    return str(item["created_by"]) if item.get("created_by") else None


@dataclass
class ProjectContext:
    project_id: str
    state_groups: dict[str, str]
    state_names: dict[str, str]  # nombre del estado (en minúsculas) -> id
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
        bridge_web_url: str = "",
        link_secret: str = "",
    ):
        self.config = config
        # lo que dice config.yaml, sin lo que se cambió desde la pantalla de administrar (ver admin.py)
        self.file_config = config
        self.plane = plane
        self.notifier = notifier
        self.triage_model = triage_model
        self.plane_web_url = plane_web_url.rstrip("/")
        # dónde ven las personas las páginas de este servicio, y con qué se firman los links que se les mandan
        self.bridge_web_url = bridge_web_url.rstrip("/")
        self.link_secret = link_secret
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
        states = self.plane.list_states(project_id)
        self._context = ProjectContext(
            project_id=project_id,
            state_groups={str(s["id"]): s["group"] for s in states},
            state_names={str(s["name"]).lower(): str(s["id"]) for s in states},
            label_ids={l["name"].lower(): str(l["id"]) for l in self.plane.list_labels(project_id)},
            user_ids_by_email={
                str(m.get("email", "")).lower(): str(m["id"]) for m in self.plane.list_members() if m.get("email")
            },
            people={str(m["id"]): _person_name(m) for m in self.plane.list_project_members(project_id)},
        )
        self._context_at = time.monotonic()
        return self._context

    # -- eventos -------------------------------------------------------------------

    # recibe cada aviso de plane y decide qué hacer según el tipo de evento
    def handle_event(self, payload: dict[str, Any]) -> str:
        event = payload.get("event")
        action = payload.get("action")
        data = payload.get("data") or {}
        if event not in ("issue", "issue_comment"):
            return "ignored"
        ctx = self.context()
        if str(data.get("project") or data.get("project_id")) != ctx.project_id:
            return "ignored: other project"
        if event == "issue_comment":
            return self._on_comment(data) if action in ("create", "created") else "ignored"
        if action in ("create", "created"):
            return self.on_ticket_created(str(data["id"]))
        if action in ("update", "updated"):
            return self.on_ticket_updated(data, payload.get("activity") or {})
        if action in ("delete", "deleted"):
            self.store.delete_ticket(str(data["id"]))
            return "deleted"
        return "ignored"

    # ticket nuevo: lo clasifica, lo asigna y deja un comentario explicando por qué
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
                present = [member for member in team.members if not self.is_away(member, today)]
                assignee = pick_assignee(
                    team.model_copy(update={"members": present}),
                    result.skills,
                    ctx.user_ids_by_email,
                    open_counts,
                    difficulty.level if difficulty else None,
                )
            if assignee:
                changes["assignees"] = [assignee.user_id]

        if changes:
            self.plane.update_work_item(ctx.project_id, item_id, changes)

        final_priority = changes.get("priority", current_priority)
        if self.config.comment_on_triage:
            comment = self._triage_comment(result, team.name, estimate, difficulty, assignee, should_assign, original)
            self.comment(item_id, comment)
        if guide or solved:
            link = self.link(solved) if solved else ""
            self.comment(item_id, guidance.comment_html(guide, solved, link))
        if questions:
            self._ask(item, questions)
        self._suggest_reply(item_id, text, result.category)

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
                f"{' · 📎 Con archivos' if self._has_files(item) else ''}"
                f"{guidance.chat_text(guide, solved, solved_ref)}",
                ticket_buttons(item_id),
            )
        logger.info("Triaged %s -> team=%s priority=%s source=%s", item_id, result.team, final_priority, result.source)
        return "triaged"

    # cambios de estado, de responsable o de etiquetas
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
        just_completed = bool(self.track_state(data).get("completed_at"))
        self.clear_alerts(data)
        if learning.on_state_changed(self, data):
            return "suggestion answered"
        if just_completed:
            self._ask_resolution(data)
        if self.state_group(data) != "completed" or "completed" not in self.config.notifications.notify_on:
            return "ignored"
        if data.get("external_source") in (RECURRING_SOURCE, OWN_SOURCE):
            return "ignored"
        requester = requester_id(data)
        text = f"✅ Resuelto: {self.ticket_ref(data)} {data.get('name', '')}"
        assignees = list(map(ref_id, data.get("assignees") or []))
        # a los que se sumaron solo se les avisa: la pregunta de si quedó bien es para quien lo pidió
        followers = [p for p in self.store.followers(str(data["id"])) if p != requester and p not in assignees]
        if followers:
            self.notify(followers, text)
        # no se le pregunta a quien lo resolvió, ni al chat general
        if requester not in self.context().people or requester in assignees:
            self.notify([requester] if requester else [], text)
            return "notified"
        item_id = str(data["id"])
        self.store.ask_feedback(item_id, self.now())
        if requester in self.private_chats():
            self.notify([requester], f"{text}\n\n¿Quedó resuelto?", confirm_buttons(item_id))
        else:
            self.notify([requester], text)
            self._ask_feedback_in_plane(item_id, requester)
        return "notified"

    # al cerrarse, se le pregunta al responsable cómo lo resolvió. la respuesta sale después en los casos parecidos
    def _ask_resolution(self, item: dict[str, Any]) -> None:
        settings = self.config.solved_cases
        if settings is None or not settings.ask_how or item.get("external_source") in (RECURRING_SOURCE, OWN_SOURCE):
            return
        ticket = self.store.ticket(str(item["id"]))
        if ticket is None or ticket.resolution:
            return
        chats = self.private_chats()
        people = [person for person in map(ref_id, item.get("assignees") or []) if person in chats]
        if not people:
            # sin telegram se puede contar con un comentario que empiece con "Solución:"
            return
        ref = f"{self.config.project.identifier}-{item.get('sequence_id', '?')}"
        # el número va en el primer renglón: así telegram sabe de qué ticket es la respuesta
        self.notify(
            people,
            f"✍️ {ref}: {guidance.RESOLUTION_QUESTION}\n{item.get('name', '')}\n\n"
            "Respondé a este mensaje con una o dos líneas. Al próximo que tenga el mismo problema le va a aparecer.",
            only_private=True,
        )

    def save_resolution(self, person: str, ref: str, text: str) -> str:
        """cómo se resolvió, contado por telegram: queda como comentario y en los casos parecidos."""
        item_id = self.comment_as(person, ref, f"Cómo se resolvió:\n{text}")
        self.store.update_ticket(item_id, resolution=text.strip()[: guidance.MAX_RESOLUTION])
        return f"📝 Anotado en {ref}. ¡Gracias! Le va a servir al próximo."

    def feedback_link(self, item_id: str, person: str) -> str:
        """la página donde quien pidió el ticket dice si quedó bien. la firma impide contestar por otro."""
        return f"{self.bridge_web_url}/conformidad/{item_id}/{person}/{self.feedback_signature(item_id, person)}"

    def feedback_signature(self, item_id: str, person: str) -> str:
        message = f"conformidad:{item_id}:{person}".encode()
        return hmac.new(self.link_secret.encode(), message, hashlib.sha256).hexdigest()[:32]

    def _ask_feedback_in_plane(self, item_id: str, person: str) -> None:
        """para quien no tiene telegram: un comentario que lo nombra, así plane le avisa, con el link para contestar."""
        if not (self.bridge_web_url and self.link_secret):
            return
        link = html.escape(self.feedback_link(item_id, person))
        self.comment(
            item_id,
            f"<p>{mention(person)} ¿quedó resuelto? Contestá con un clic: "
            f'<a href="{link}" target="_blank" rel="noopener noreferrer">{link}</a></p>',
        )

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
            ticket_buttons(str(data["id"])),
        )
        return "notified"

    # comentario nuevo en plane: se avisa con _notify_comment
    def _on_comment(self, data: dict[str, Any]) -> str:
        if data.get("external_source") == OWN_SOURCE:
            return "ignored"
        item = self.plane.get_work_item(self.context().project_id, ref_id(data["issue"]))
        content = data.get("comment_html") or ""
        mentioned = re.findall(r'entity_identifier="([0-9a-f-]{36})"', content)
        self._save_resolution_from_plane(str(item["id"]), content)
        return "notified" if self._notify_comment(item, ref_id(data["actor"]), content, mentioned) else "ignored"

    def _note_first_response(self, item: dict[str, Any], author: str) -> None:
        """la primera vez que comenta alguien que no es quien lo pidió ni alguien que se sumó. va a números."""
        ticket = self.store.ticket(str(item["id"]))
        if ticket is None or ticket.first_response_at is not None or not author or author == requester_id(item):
            return
        if author not in self.store.followers(ticket.id):
            self.store.update_ticket(ticket.id, first_response_at=self.now())

    def _save_resolution_from_plane(self, item_id: str, content: str) -> None:
        """quien no tiene telegram puede contar cómo se resolvió con un comentario que empiece con "Solución:"."""
        head, _, rest = self._comment_text(content).partition(":")
        if f"{normalize(head.strip())}:" in guidance.RESOLUTION_PREFIXES and rest.strip():
            self.store.update_ticket(item_id, resolution=rest.strip()[: guidance.MAX_RESOLUTION])

    # si contesta alguien que no es el responsable, se van las etiquetas de trabado y de esperando al cliente
    def _notify_comment(self, item: dict[str, Any], author: str, content: str, mentioned: Iterable[str] = ()) -> bool:
        """les avisa al responsable, a quien lo pidió y a los mencionados, menos a quien escribió."""
        self._note_first_response(item, author)
        assignees = [ref_id(assignee) for assignee in item.get("assignees") or []]
        if author not in assignees:
            # alguien le contestó a quien estaba trabado o esperando una respuesta
            self._drop_labels(item, {self._label_id(STUCK_LABEL), self._label_id(WAITING_LABEL)})
        involved = [*assignees, requester_id(item), *self.store.followers(str(item["id"])), *mentioned]
        people = [person for person in dict.fromkeys(involved) if person and person != author]
        if not people or "commented" not in self.config.notifications.notify_on:
            return False
        text = self._comment_text(content)
        self.notify(
            people,
            f"💬 {self.ticket_ref(item)} {item.get('name', '')}\n{self.name_of(author)} comentó:\n\n"
            f"{text[:MAX_COMMENT]}{'…' if len(text) > MAX_COMMENT else ''}\n\n↩️ Para contestar, respondé a este mensaje.",
            only_private=True,
        )
        return True

    def _comment_text(self, content: str) -> str:
        """el comentario sin html, con un renglón por párrafo y los nombres de los mencionados."""
        names = re.sub(
            r'<mention-component[^>]*entity_identifier="([^"]*)"[^>]*>',
            lambda found: html.escape(f"@{self.name_of(found[1])}"),
            content,
        )
        lines = re.sub(r"<br\s*/?>|</(?:p|li|h\d|blockquote|pre)>", "\n", names)
        text = html.unescape(re.sub(r"<[^>]+>", "", lines))
        return re.sub(r"\s*\n\s*", "\n", text).strip() or "(una imagen o un archivo)"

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

    def track_state(self, item: dict[str, Any]) -> dict[str, Any]:
        """anota cuándo se empezó y cuándo se terminó un ticket. devuelve lo que cambió."""
        ticket = self.store.ticket(str(item["id"]))
        group = self.state_group(item)
        if ticket is None or group is None:
            return {}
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
        return changes

    # -- auxiliares ----------------------------------------------------------------

    def private_chats(self) -> dict[str, str]:
        """el chat de telegram de cada persona (id) que lo conectó."""
        user_ids = self.context().user_ids_by_email
        return {
            user_ids[member.email.lower()]: member.telegram_chat_id
            for team in self.config.teams
            for member in team.members
            if member.telegram_chat_id and member.email.lower() in user_ids
        }

    def person_of_chat(self, chat_id: str) -> str | None:
        return next((person for person, chat in self.private_chats().items() if chat == chat_id), None)

    def notify(
        self, people: Iterable[str], text: str, buttons: Sequence[Button] = (), only_private: bool = False
    ) -> None:
        """le avisa a cada persona (ids) en su chat privado. si no tiene, o no hay nadie, va al chat general.

        con ``only_private``, al general no va nunca.
        """
        chats = self.private_chats()
        self.notifier.send(text, [chats.get(user_id, "") for user_id in people], buttons, only_private)

    def comment(self, item_id: str, comment_html: str) -> None:
        self.plane.add_comment(self.context().project_id, item_id, comment_html, OWN_SOURCE)

    def is_away(self, member: Member, day: date) -> bool:
        """si ese día no trabaja, según config.yaml o lo que avisó por telegram."""
        return member.is_away(day) or any(a.start <= day <= a.end for a in self.store.absences(member.email))

    def email_of(self, person: str) -> str:
        return next(email for email, user_id in self.context().user_ids_by_email.items() if user_id == person)

    def name_of(self, person: str) -> str:
        return self.context().people.get(person, "Alguien")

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
        group = self.state_group(item)
        # la de trabado y la de esperando siguen mientras esté abierto
        kept = (STUCK_LABEL, WAITING_LABEL)
        alerts = [a for a in self.config.alert_labels if a not in kept or group not in OPEN_GROUPS]
        if group not in WAITING_GROUPS:
            self._drop_labels(item, {self._label_id(alert) for alert in alerts})

    def has_alert(self, item: dict[str, Any], alert: AlertLabel) -> bool:
        label_id = self._label_id(alert)
        return bool(label_id) and label_id in {ref_id(label) for label in item.get("labels") or []}

    def _label_id(self, alert: AlertLabel) -> str | None:
        return self.context().label_ids.get(alert.label.lower())

    def _drop_labels(self, item: dict[str, Any], dropped: set[str | None]) -> None:
        if not dropped & {ref_id(i) for i in item.get("labels") or []}:
            return
        # se vuelve a leer, por si cambió hace un instante
        project_id, item_id = self.context().project_id, str(item["id"])
        labels = [ref_id(i) for i in self.plane.get_work_item(project_id, item_id).get("labels") or []]
        kept = [label for label in labels if label not in dropped]
        if kept != labels:
            self.plane.update_work_item(project_id, item_id, {"labels": kept})

    # -- lo que hace una persona sin entrar a plane --------------------------------

    def create_request(
        self, person: str, title: str, details: str, source: str, files: bool = False, **fields: Any
    ) -> dict[str, Any]:
        """crea un ticket en nombre de alguien (id). después llega el aviso de plane y se clasifica como cualquiera."""
        payload = {
            "name": title,
            "description_html": f"{paragraphs(details)}<p>{SIGNATURES[source]} {mention(person)}{WITH_FILES if files else ''}</p>",
            "external_source": source,
            **fields,
        }
        return self.plane.create_work_item(self.context().project_id, payload)

    def create_from_telegram(
        self, person: str, title: str, details: str, message_id: str, files: bool = False
    ) -> dict[str, str]:
        try:
            item = self.create_request(person, title, details, TELEGRAM_SOURCE, files, external_id=message_id)
        except PlaneError as exc:
            if exc.status_code != 409:
                raise
            # ya se había creado con ese mismo mensaje
            item = self.plane.get_work_item(self.context().project_id, str(json.loads(exc.body)["id"]))
        return {**self.created(item), "id": str(item["id"])}

    # el botón lo tomo de telegram
    def take(self, item_id: str, person: str) -> tuple[str, bool]:
        """le da el ticket a la persona y lo pone en curso. devuelve qué pasó y si sigue abierto."""
        item = self.plane.get_work_item(self.context().project_id, item_id)
        ref = self.created(item)["ref"]
        if self.state_group(item) not in OPEN_GROUPS:
            return f"{ref} ya estaba cerrado", False
        changes: dict[str, Any] = {}
        if person not in map(ref_id, item.get("assignees") or []):
            changes["assignees"] = [person]
        started = self._first_state("started")
        if started and self.state_group(item) in WAITING_GROUPS:
            changes["state"] = started
        labels = [ref_id(label) for label in item.get("labels") or []]
        if self._label_id(STUCK_LABEL) in labels:
            changes["labels"] = [label for label in labels if label != self._label_id(STUCK_LABEL)]
        if not changes:
            return f"{ref} ya era tuyo y está en curso", True
        self._change_for(item_id, person, changes, "tomó este ticket")
        return f"{ref} tomado y en curso", True

    # el botón terminado de telegram. nunca manda a la columna resúmenes
    def finish(self, item_id: str, person: str) -> str:
        item = self.plane.get_work_item(self.context().project_id, item_id)
        ref = self.created(item)["ref"]
        if self.state_group(item) not in OPEN_GROUPS:
            return f"{ref} ya estaba cerrado"
        self._change_for(item_id, person, {"state": self._first_state("completed")}, "terminó este ticket")
        return f"{ref} terminado"

    def _change_for(
        self, item_id: str, person: str, changes: dict[str, Any], done: str, where: str = "Telegram"
    ) -> None:
        self.plane.update_work_item(self.context().project_id, item_id, changes)
        # en la actividad de plane figura la cuenta del servicio, así que se anota quién fue
        self.comment(item_id, f"<p>{html.escape(self.name_of(person))} {done} desde {where}.</p>")

    def _first_state(self, group: str) -> str | None:
        # la columna de resúmenes también es "terminado", pero ahí no va un ticket que se cierra
        summaries = self.summary_state()
        return next(
            (
                state_id
                for state_id, found in self.context().state_groups.items()
                if found == group and state_id != summaries
            ),
            None,
        )

    # la columna resúmenes la crea el bootstrap; el nombre se cambia con column en weekly_report
    def summary_state(self) -> str | None:
        """la columna de los resúmenes, si está configurada y ya existe en plane."""
        report = self.config.weekly_report
        return self.context().state_names.get(report.column.lower()) if report else None

    def attach(
        self, item_id: str, name: str, mime: str, content: bytes, external_id: str, source: str = TELEGRAM_SOURCE
    ) -> str | None:
        """adjunta un archivo y devuelve su id. si ese mismo ya estaba, no lo repite."""
        project_id = self.context().project_id
        try:
            return self.plane.attach(project_id, item_id, name, mime, content, source, external_id)
        except PlaneError as exc:
            if exc.status_code != 409:
                raise
            # plane dice cuál era el que ya estaba
            try:
                return str(json.loads(exc.body)["id"])
            except (ValueError, KeyError, TypeError):
                return None

    def add_images(self, item_id: str, person: str, images: Sequence[str]) -> None:
        """las fotos que llegaron después del comentario, por ejemplo las de un álbum, en un comentario aparte."""
        if images:
            self.comment(item_id, self._signature(person) + images_html(images))

    def add_images_to_description(self, item_id: str, images: Sequence[str]) -> None:
        """muestra las fotos de un pedido nuevo en la descripción, además de dejarlas como adjuntos."""
        if not images:
            return
        project_id = self.context().project_id
        description = self.plane.get_work_item(project_id, item_id).get("description_html") or ""
        self.plane.update_work_item(project_id, item_id, {"description_html": description + images_html(images)})

    def ref_of(self, item_id: str) -> str:
        return self.created(self.plane.get_work_item(self.context().project_id, item_id))["ref"]

    def confirm(self, item_id: str, person: str) -> str:
        self.store.answer_feedback(item_id, True, self.now())
        self.comment(item_id, f"<p>{html.escape(self.name_of(person))} confirmó que quedó resuelto.</p>")
        return "¡Gracias por avisar!"

    def reopen(self, item_id: str, person: str, where: str = "Telegram") -> str:
        """quien lo pidió dice que sigue igual: vuelve a estar en curso y se le avisa al responsable."""
        item = self.plane.get_work_item(self.context().project_id, item_id)
        ref, name = self.created(item)["ref"], self.name_of(person)
        if self.state_group(item) in OPEN_GROUPS:
            return f"{ref} ya estaba abierto"
        self.store.answer_feedback(item_id, False, self.now())
        state = self._first_state("started") or self._first_state("unstarted")
        self._change_for(item_id, person, {"state": state}, "avisó que sigue igual y reabrió este ticket", where)
        self.notify(
            [ref_id(assignee) for assignee in item.get("assignees") or []],
            f"🔁 {self.ticket_ref(item)} {item.get('name', '')}\n{name} avisó que sigue igual, así que está abierto otra vez.",
            ticket_buttons(item_id),
        )
        where_to_tell = "respondé a este aviso" if where == "Telegram" else "dejá un comentario en el ticket"
        return f"{ref} abierto otra vez. Si querés contar qué pasa, {where_to_tell}"

    def report_stuck(self, person: str, ref: str, text: str, missing_data: bool) -> str:
        """marca el ticket como trabado y le avisa a quien lo pidió, si falta un dato, o al equipo."""
        item = self.plane.get_by_ref(ref)
        if self.state_group(item) not in OPEN_GROUPS:
            return f"{ref} ya estaba cerrado"
        item_id, name = str(item["id"]), self.name_of(person)
        requester = requester_id(item)
        ask_requester = missing_data and requester not in (None, person)
        needs = "necesita un dato para seguir" if missing_data else "se trabó y necesita ayuda"
        self.add_alert(item, STUCK_LABEL)
        self.comment(
            item_id, f"<p><strong>{html.escape(name)}</strong> {needs} (desde Telegram):</p>{paragraphs(text)}"
        )
        self.notify(
            [requester] if ask_requester else self._teammates(item_id, person),
            f"{'❓' if missing_data else '🙋'} {self.ticket_ref(item)} {item.get('name', '')}\n{name} {needs}:\n\n"
            f"{text[:MAX_COMMENT]}\n\n↩️ Para contestar, respondé a este mensaje.",
            () if ask_requester else ticket_buttons(item_id),
        )
        return f"Listo, le avisé {f'a {self.name_of(requester)}' if ask_requester else 'al equipo'}"

    def _teammates(self, item_id: str, person: str) -> list[str]:
        """los demás del equipo del ticket que hoy trabajan."""
        ticket = self.store.ticket(item_id)
        today, user_ids = local(self.config.work_hours, self.now()).date(), self.context().user_ids_by_email
        team = next((team for team in self.config.teams if ticket and team.key == ticket.final_team), None)
        present = [m.email.lower() for m in (team.members if team else []) if not self.is_away(m, today)]
        return [user_ids[email] for email in present if email in user_ids and user_ids[email] != person]

    def comment_as(self, person: str, ref: str, text: str, images: Sequence[str] = (), where: str = "Telegram") -> str:
        """agrega un comentario en nombre de alguien (id), con sus fotos a la vista, y les avisa a los demás.

        devuelve el id del ticket.
        """
        item = self.plane.get_by_ref(ref)
        content = paragraphs(text)
        self.comment(str(item["id"]), self._signature(person, where) + content + images_html(images))
        self._notify_comment(item, person, content)
        return str(item["id"])

    # el ¿no es este?: los pedidos abiertos que se parecen, para sumarse en vez de crear otro
    def similar_open(self, text: str) -> list[Ticket]:
        """tickets abiertos que parecen lo mismo que un pedido que todavía no se cargó, primero el más parecido.

        sirve para preguntar "¿no es este?" antes de crear un repetido. usa el mismo parecido que los repetidos.
        """
        settings = self.config.duplicates
        if settings is None or not text.strip():
            return []
        # todavía no tiene tipo, así que no cuentan las palabras de ningún tipo ("no anda", "error")
        ignored = {keyword for rule in self.config.rules if rule.category for keyword in rule.keywords}
        scored = [
            (guidance.ticket_similarity(text, ticket, ignored), ticket)
            for ticket in self.store.tickets()
            # de un repetido se muestra el primero, que es donde se trabaja
            if not ticket.closed and not ticket.duplicate_of and ticket.sequence_id is not None
        ]
        found = sorted((pair for pair in scored if pair[0] >= settings.similarity), key=lambda pair: -pair[0])
        return [ticket for _, ticket in found[:MAX_SIMILAR]]

    # antes de crear un pedido, por el formulario o por telegram, se muestran los pasos para probar primero
    # y el caso ya resuelto. si con eso se arregló, la persona toca se resolvió y no se crea nada
    def help_before_request(self, text: str) -> tuple[Guide | None, Ticket | None]:
        """la guía y el caso ya resuelto que podrían alcanzar para no tener que cargar el pedido."""
        if not text.strip():
            return None, None
        ignored = {keyword for rule in self.config.rules if rule.category for keyword in rule.keywords}
        guide = guidance.find_guide(self.config.guides, text)
        solved = guidance.find_solved(self.config.solved_cases, self.store.tickets(), text, ignored, self.now())
        return guide, solved

    def similar_summary(self, ticket: Ticket) -> dict[str, str]:
        ref = self.short_ref(ticket)
        url = f"{self.plane_web_url}/{self.config.workspace_slug}/browse/{ref}/"
        return {"id": ticket.id, "ref": ref, "name": ticket.name, "url": url}

    def can_join(self, item_id: str) -> bool:
        ticket = self.store.ticket(item_id)
        return ticket is not None and not ticket.closed

    # sumarse a un ticket abierto: el pedido queda como comentario y a la persona le llegan las novedades
    def join(
        self, person: str, item_id: str, text: str, images: Sequence[str] = (), where: str = "Telegram"
    ) -> dict[str, str]:
        """quien iba a pedir lo mismo se suma a un ticket abierto: su pedido queda como comentario y se entera
        de las novedades. devuelve el número y el link del ticket."""
        answer = self.created(self.plane.get_work_item(self.context().project_id, item_id))
        # primero se anota como seguidor: su comentario no cuenta como primera respuesta
        self.store.add_follower(item_id, person)
        self.comment_as(person, answer["ref"], f"Necesito lo mismo:\n{text}", images, where)
        return answer

    # mis pedidos: lo que pidió una persona (id), o a lo que se sumó, para ver cómo va sin entrar a plane
    def requests_of(self, person: str) -> list[dict[str, Any]]:
        """primero los abiertos, del más nuevo al más viejo; después los cerrados de los últimos días."""
        followed = self.store.followed_by(person)
        since = self.now() - timedelta(days=CLOSED_REQUEST_DAYS)
        found = []
        for item in self.plane.list_work_items(self.context().project_id):
            if item.get("external_source") == OWN_SOURCE:
                continue
            joined = str(item["id"]) in followed
            if requester_id(item) != person and not joined:
                continue
            group = self.state_group(item) or "backlog"
            changed = datetime.fromisoformat(str(item.get("updated_at") or item.get("created_at") or since.isoformat()))
            if group not in OPEN_GROUPS and changed < since:
                continue
            assignees = [self.name_of(ref_id(a)) for a in item.get("assignees") or []]
            found.append(
                {
                    **self.created(item),
                    "name": item.get("name", ""),
                    "status": REQUEST_STATUS.get(group, "Todavía no empezó"),
                    "open": group in OPEN_GROUPS,
                    "assignees": assignees,
                    "joined": joined,
                    "created_at": str(item.get("created_at") or ""),
                }
            )
        found.sort(key=lambda request: request["created_at"], reverse=True)
        found.sort(key=lambda request: not request["open"])
        return found[:MAX_REQUESTS]

    def solved_with_resolution(self) -> list[Ticket]:
        """los resueltos en los que alguien contó cómo, del más nuevo al más viejo. para la página de ayuda."""
        days = self.config.solved_cases.days if self.config.solved_cases else 180
        since = self.now() - timedelta(days=days)
        solved = [t for t in self.store.tickets() if t.resolution and t.completed_at and t.completed_at >= since]
        return sorted(solved, key=lambda t: t.completed_at or since, reverse=True)

    def item_id_of(self, ref: str) -> str:
        return str(self.plane.get_by_ref(ref)["id"])

    def _signature(self, person: str, where: str = "Telegram") -> str:
        return f"<p><strong>{html.escape(self.name_of(person))}</strong> (desde {html.escape(where)}):</p>"

    def create_own_ticket(
        self,
        name: str,
        description_html: str,
        people: list[str],
        closed: bool = False,
        state: str | None = None,
        **fields: Any,
    ) -> str:
        """crea un ticket del propio servicio y les avisa a ``people`` (ids)."""
        ctx = self.context()
        payload = {"name": name, "description_html": description_html, "external_source": OWN_SOURCE, **fields}
        done = state or self._first_state("completed")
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

    def _suggest_reply(self, item_id: str, text: str, category: str | None) -> None:
        """una respuesta sugerida por la ia con los casos parecidos ya resueltos (ai.suggest_reply)."""
        suggest = getattr(self.triage_model, "suggest", None)
        if not (self.config.ai.enabled and self.config.ai.suggest_reply and suggest):
            return
        examples = guidance.solved_examples(
            self.config.solved_cases, self.store.tickets(), text, self._category_words(category), self.now()
        )
        examples = [case for case in examples if case.id != item_id]
        if not examples:
            return
        answer = suggest(guidance.SUGGESTION_SYSTEM, guidance.suggestion_prompt(text, examples))
        if answer:
            refs = [self.short_ref(case) for case in examples]
            self.comment(item_id, guidance.suggestion_html(answer, examples, refs))

    def _category_words(self, category: str | None) -> set[str]:
        """las palabras que definen el tipo ("no anda", "error"): no dicen de qué problema se trata."""
        return {keyword for rule in self.config.rules if rule.category == category for keyword in rule.keywords}

    # si parece el mismo problema que otro de estos días, se dice y va a la misma persona.
    # el parecido se calcula en similarity.py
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
            if not self.is_away(member, today)
        }
        for user_id in map(ref_id, (item or {}).get("assignees") or []):
            if user_id in emails:
                return Candidate(user_id, emails[user_id], open_counts.get(user_id, 0), 0)
        return None

    @staticmethod
    def _has_files(item: dict[str, Any]) -> bool:
        return item.get("external_source") in SIGNATURES and f"{WITH_FILES}</p>" in (item.get("description_html") or "")

    # si un error llega con pocos datos, se pregunta lo que falta y se pone la etiqueta faltan datos
    def _missing_info(self, item: dict[str, Any], text: str, category: str | None) -> list[str]:
        has_image = self._has_files(item) or bool(
            re.search(r"<(img|image-component)\b", item.get("description_html") or "")
        )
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
        self.comment(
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
