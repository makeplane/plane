# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""configuración del tickets-bridge.

todo lo que un equipo puede querer personalizar está en un archivo yaml (ver
``config.example.yaml``): equipos, personas y sus habilidades, tipos, reglas por
palabra clave y avisos. las claves secretas vienen de variables de entorno.
"""

from __future__ import annotations

import os
import re
from datetime import date, time
from pathlib import Path
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator

Priority = Literal["urgent", "high", "medium", "low", "none"]


def _clock(value: Any) -> Any:
    # sin comillas, yaml lee 18:00 como el número 1080 (los minutos desde la medianoche)
    return time(value // 60, value % 60) if isinstance(value, int) and 0 <= value < 24 * 60 else value


ClockTime = Annotated[time, BeforeValidator(_clock)]


def plain_text(value: Any) -> str:
    """un valor simple como texto, escrito igual que en json: true y no True."""
    return str(value).lower() if isinstance(value, bool) else str(value)


def _text_list(value: Any) -> Any:
    return [plain_text(v) for v in (value if isinstance(value, list) else [value])]


class Absence(BaseModel):
    """días en los que una persona no recibe tickets, con el primero y el último incluidos."""

    model_config = ConfigDict(populate_by_name=True)

    start: date = Field(alias="from")
    end: date = Field(alias="to")

    @model_validator(mode="after")
    def _check_order(self) -> Absence:
        if self.end < self.start:
            raise ValueError(f"absence ends ({self.end}) before it starts ({self.start})")
        return self


class Member(BaseModel):
    # el número de chat se puede escribir sin comillas
    model_config = ConfigDict(coerce_numbers_to_str=True)

    email: str
    # su chat privado con el bot. vacío: sus avisos van al chat general
    telegram_chat_id: str = ""
    skills: list[str] = Field(default_factory=list)
    # con esta cantidad de tickets abiertos deja de recibir nuevos automáticamente
    max_open: int = 8
    # dificultad máxima (1 a 5) que recibe automáticamente
    max_difficulty: int = Field(default=5, ge=1, le=5)
    away: list[Absence] = Field(default_factory=list)

    def is_away(self, day: date) -> bool:
        return any(absence.start <= day <= absence.end for absence in self.away)


class Team(BaseModel):
    key: str
    name: str
    label: str
    color: str = "#3f76ff"
    description: str = ""
    members: list[Member] = Field(default_factory=list)


class Category(BaseModel):
    key: str
    label: str
    color: str = "#a3a3a3"
    description: str = ""
    # lo habitual para este tipo de ticket, si ninguna regla da algo más específico
    estimate: str | None = None
    difficulty: int | None = None


class Estimate(BaseModel):
    """tiempo estimado para resolver un ticket, se muestra como etiqueta.

    plane tiene su propio campo "estimate", pero su api pública no lo expone.
    """

    key: str
    name: str
    label: str
    color: str = "#14b8a6"
    description: str = ""
    # horas de trabajo que representa, para comparar con lo que tardó de verdad en el resumen semanal
    hours: float | None = Field(default=None, gt=0)


class Difficulty(BaseModel):
    """qué tan difícil es un ticket, de 1 (lo hace cualquiera) a 5 (un proyecto para alguien experto)."""

    level: int = Field(ge=1, le=5)
    label: str
    color: str = "#eab308"
    description: str = ""


class QuickTasks(BaseModel):
    """los tickets fáciles y cortos reciben esta prioridad, salvo que una regla ya haya decidido otra."""

    max_difficulty: int = Field(ge=1, le=5)
    max_estimate: str
    priority: Priority = "high"


class Rule(BaseModel):
    """regla por palabra clave: si alguna aparece en el ticket, se aplica el resto.

    con ``and_keywords``, además tiene que aparecer al menos una de esas.
    """

    keywords: list[str]
    and_keywords: list[str] = Field(default_factory=list)
    team: str | None = None
    category: str | None = None
    priority: Priority | None = None
    estimate: str | None = None
    difficulty: int | None = None
    # habilidades que pide el ticket: dentro del equipo elegido va primero quien las tenga
    skills: list[str] = Field(default_factory=list)


class StateDef(BaseModel):
    name: str
    group: Literal["backlog", "unstarted", "started", "completed", "cancelled"]
    color: str = "#a3a3a3"


class ProjectConfig(BaseModel):
    name: str = "Tickets"
    identifier: str = "TCK"
    description: str = "Tickets internos entre equipos"
    states: list[StateDef] = Field(default_factory=list)


class Notifications(BaseModel):
    # slack, google_chat y mattermost aceptan {"text": ...}; discord usa {"content": ...}; telegram, un bot
    kind: Literal["none", "slack", "discord", "google_chat", "mattermost", "telegram"] = "none"
    # assigned: alguien le pasó el ticket a otra persona desde plane
    # commented: alguien comentó en un ticket. solo por privado en telegram, para no llenar el chat general
    notify_on: list[Literal["created", "urgent", "assigned", "commented", "completed"]] = Field(
        default_factory=lambda: ["created", "urgent"]
    )


class WorkHours(BaseModel):
    """horario de la oficina: las alertas y los tiempos del resumen cuentan solo estas horas."""

    model_config = ConfigDict(populate_by_name=True)

    timezone: str = "America/Argentina/Buenos_Aires"
    # 1 es lunes y 7 es domingo
    days: list[int] = Field(default_factory=lambda: [1, 2, 3, 4, 5], min_length=1)
    start: ClockTime = Field(default=time(9), alias="from")
    end: ClockTime = Field(default=time(18), alias="to")

    @model_validator(mode="after")
    def _check_values(self) -> WorkHours:
        if self.end <= self.start:
            raise ValueError("work_hours must end after they start")
        if not set(self.days) <= set(range(1, 8)):
            raise ValueError("work_hours days go from 1 (monday) to 7 (sunday)")
        ZoneInfo(self.timezone)
        return self


class AlertLabel(BaseModel):
    label: str
    color: str
    description: str


# plane no avisa los comentarios que entran por su api, pero sí los cambios de etiquetas.
# por eso cada alerta pone además una etiqueta, que se saca sola cuando alguien empieza el ticket.
MISSING_INFO_LABEL = AlertLabel(label="Faltan datos", color="#f59e0b", description="Hay preguntas en los comentarios.")
FORGOTTEN_LABEL = AlertLabel(label="Sin atender", color="#dc2626", description="Lleva demasiado tiempo sin empezar.")
# esta sigue aunque el ticket esté en curso: se va cuando alguien contesta, lo toma o se cierra
STUCK_LABEL = AlertLabel(label="Trabado", color="#7c3aed", description="Alguien avisó que no puede seguir.")
# la pone a mano el responsable: mientras esté, el ticket no cuenta como olvidado. se va cuando contesta otro
WAITING_LABEL = AlertLabel(
    label="Esperando al cliente", color="#0ea5e9", description="Se espera una respuesta de afuera para seguir."
)


class Question(BaseModel):
    ask: str
    # si el ticket ya tiene alguna de estas palabras, no hace falta preguntar
    unless: list[str] = Field(default_factory=list)
    # una imagen en la descripción también la responde
    unless_image: bool = False


class MissingInfo(BaseModel):
    """preguntas para los tickets que llegan con pocos datos."""

    categories: list[str]
    # con más palabras que estas se considera que el ticket ya está explicado
    max_words: int = 15
    questions: list[Question]


class Duplicates(BaseModel):
    """avisa si un ticket nuevo parece el mismo problema que otro abierto hace poco."""

    categories: list[str]
    days: int = Field(default=3, ge=1)
    # de 0 a 1: cuánto se tienen que parecer
    similarity: float = Field(default=0.5, gt=0, le=1)
    # lo recibe la misma persona que ya está con el primero
    same_assignee: bool = True


class Guide(BaseModel):
    """pasos que escribió el equipo para un problema común.

    se muestra si aparece alguna de las ``keywords`` y, con ``and_keywords``, además alguna de esas.
    """

    # una clave mal escrita haría aparecer la guía donde no va, así que es un error
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)
    keywords: list[str] = Field(min_length=1)
    and_keywords: list[str] = Field(default_factory=list)
    steps: list[str] = Field(min_length=1)
    # lo que puede probar quien pide, antes de cargar el ticket. sin esto se le muestran los ``steps``
    try_first: list[str] = Field(default_factory=list)

    @property
    def steps_for_requester(self) -> list[str]:
        return self.try_first or self.steps


class SolvedCases(BaseModel):
    """en un ticket nuevo, señala uno parecido que ya se resolvió."""

    days: int = Field(default=180, ge=1)
    # de 0 a 1: cuánto se tienen que parecer
    similarity: float = Field(default=0.5, gt=0, le=1)
    # al cerrarse un ticket, le pregunta por telegram al responsable cómo lo resolvió
    ask_how: bool = True


class Waiting(BaseModel):
    """tickets con la etiqueta "Esperando al cliente": no hay avisos de olvidado mientras se espera."""

    # horas laborales esperando: después se le recuerda al responsable que vuelva a escribirle
    remind_after: float = Field(default=16, gt=0)


class ReminderSteps(BaseModel):
    """horas laborales sin empezar: con ``first`` avisa al responsable y con ``again`` a todo el equipo."""

    first: float = Field(gt=0)
    again: float | None = None

    @model_validator(mode="after")
    def _check_order(self) -> ReminderSteps:
        if self.again is not None and self.again <= self.first:
            raise ValueError("reminder 'again' must be greater than 'first'")
        return self


class WeeklyReport(BaseModel):
    # 1 es lunes y 7 es domingo
    day: int = Field(default=1, ge=1, le=7)
    at: ClockTime = time(9)
    # emails de quienes lo reciben
    to: list[str] = Field(default_factory=list)
    # columna del tablero donde quedan todos los resúmenes, aparte de los tickets terminados
    column: str = Field(default="Resúmenes", min_length=1, max_length=60)


class DailySummary(BaseModel):
    """cada día laboral, a cada persona con telegram, sus tickets abiertos."""

    at: ClockTime = time(9)


class RecurringTicket(BaseModel):
    """un ticket que se crea solo cada semana o cada mes."""

    # una clave mal escrita cambiaría cuándo se crea, así que es un error
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    title: str = Field(min_length=1, max_length=200)
    details: str = ""
    # uno de los dos. en weekdays, 1 es lunes. si el mes no tiene ese día, se usa el último
    weekdays: list[Annotated[int, Field(ge=1, le=7)]] = Field(default_factory=list)
    month_day: int | None = Field(default=None, ge=1, le=31)
    at: ClockTime = time(9)
    team: str | None = None
    # email del responsable. sin esto, o si está de vacaciones, se elige como en cualquier ticket
    assignee: str | None = None
    priority: Priority | None = None

    @model_validator(mode="after")
    def _check_days(self) -> RecurringTicket:
        if bool(self.weekdays) == (self.month_day is not None):
            raise ValueError(f"recurring '{self.name}' needs either weekdays or month_day")
        return self


class Board(BaseModel):
    """lo que muestran las tarjetas del tablero de plane: cuánto le queda a cada ticket y si está quieto."""

    # horas laborales para resolver un ticket desde que entra, según la prioridad. las que no están no tienen límite
    limits: dict[Priority, float] = Field(default_factory=dict)
    # cuando queda esta parte del tiempo o menos, el límite se pinta naranja
    soon: float = Field(default=0.25, gt=0, lt=1)
    # días laborales sin ningún cambio para marcar la tarjeta como quieta. vacío lo apaga
    still_after: float | None = Field(default=3, gt=0)

    @field_validator("limits")
    @classmethod
    def _positive(cls, limits: dict[str, float]) -> dict[str, float]:
        for priority, hours in limits.items():
            if hours <= 0:
                raise ValueError(f"board.limits.{priority}: tiene que ser más de 0 horas")
        return limits


class Dashboard(BaseModel):
    title: str = "Tickets en números"


class Learning(BaseModel):
    """propone palabras nuevas cuando las personas corrigen el equipo o el tipo de varios tickets."""

    # en cuántos tickets corregidos tiene que aparecer una palabra para proponerla
    min_tickets: int = Field(default=2, ge=2)
    # email de quien acepta o rechaza las propuestas
    reviewer: str | None = None


class FormQuestion(BaseModel):
    """una pregunta del formulario para un tipo de pedido."""

    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=120)
    # ejemplo que se ve gris dentro del cuadro
    placeholder: str = Field(default="", max_length=200)
    required: bool = False


class RequestType(BaseModel):
    """un tipo de pedido del formulario, con lo que hay que contestar para que no falten datos."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    questions: list[FormQuestion] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def _labels_are_unique(self) -> RequestType:
        labels = [question.label for question in self.questions]
        if len(labels) != len(set(labels)):
            raise ValueError(f"{self.name}: hay dos preguntas iguales")
        return self


class FormConfig(BaseModel):
    title: str = "¿Qué necesitás?"
    # si hay tipos, el formulario pregunta cuál es y muestra sus preguntas. "Otra cosa" siempre está
    request_types: list[RequestType] = Field(default_factory=list)

    @model_validator(mode="after")
    def _names_are_unique(self) -> FormConfig:
        names = [kind.name for kind in self.request_types]
        if len(names) != len(set(names)):
            raise ValueError("form.request_types: hay dos tipos con el mismo nombre")
        return self

    def request_type(self, name: str) -> RequestType | None:
        return next((kind for kind in self.request_types if kind.name == name), None)


class QuickReply(BaseModel):
    """un texto ya armado para contestar en un ticket. aparece en el cuadro de comentarios de plane."""

    title: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=5000)


class InboundSource(BaseModel):
    """un sistema que puede crear tickets mandando un aviso (webhook) a /webhooks/entrada/<name>.

    en los textos, {pedido.numero} se reemplaza por ese dato del aviso.
    """

    # un "when" mal escrito dejaría pasar todos los avisos, así que una clave desconocida es un error
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    title: str = Field(min_length=1)
    description: str = ""
    # lo que identifica al aviso en el otro sistema: si llega dos veces, se crea un solo ticket
    external_id: str = Field(pattern=r"\{[\w.-]+\}")
    # solo crea el ticket si cada dato tiene alguno de estos valores
    when: dict[str, Annotated[list[str], BeforeValidator(_text_list)]] = Field(default_factory=dict)
    # sin esto, la prioridad la deciden las reglas
    priority: Priority | None = None


class AIConfig(BaseModel):
    enabled: bool = True
    model: str = "claude-opus-5-5"
    effort: Literal["low", "medium", "high", "xhigh", "max"] = "low"
    extra_instructions: str = ""
    # al entrar un ticket, la ia escribe una respuesta sugerida a partir de casos parecidos ya resueltos.
    # solo si hay alguno con la solución anotada: sin casos no inventa
    suggest_reply: bool = True


class Health(BaseModel):
    """si las revisiones fallan varias veces seguidas, le avisa por telegram a quien administra."""

    model_config = ConfigDict(extra="forbid")

    # emails de quienes reciben el aviso. tienen que tener telegram_chat_id; si nadie tiene, va al chat general
    notify: list[str] = Field(default_factory=list)
    # cuántas revisiones seguidas tienen que fallar (son cada 5 minutos)
    after_failures: int = Field(default=3, ge=1)


class Solution(BaseModel):
    """el botón "pedir solución" del ticket: opencode lee el ticket y el código y deja una propuesta como comentario.

    opencode corre aparte (integrations/opencode/servidor), con una copia del código y sin poder cambiar nada.
    """

    model_config = ConfigDict(extra="forbid")

    # dónde escucha opencode, visto desde este servicio
    url: str = "http://opencode:4096"
    # proveedor/modelo, como los nombra opencode. los gratis mandan los tickets a terceros: mejor uno pago
    model: str = "opencode/deepseek-v4.1-flash-free"
    # la carpeta con el código, adentro del contenedor de opencode
    directory: str = "/codigo"
    # cuántos pedidos por día en toda la oficina, para que no se dispare el gasto
    per_day: int = Field(default=20, ge=1)
    # cuánto se espera la respuesta antes de cortar
    minutes: int = Field(default=10, ge=1, le=60)
    # cuántas búsquedas y lecturas puede hacer antes de que se le pida contestar con lo que tiene. menos es más rápido
    max_steps: int = Field(default=14, ge=3, le=60)
    extra_instructions: str = ""

    @field_validator("model")
    @classmethod
    def _provider_and_model(cls, value: str) -> str:
        if "/" not in value.strip("/"):
            raise ValueError("model va como proveedor/modelo, por ejemplo anthropic/claude-sonnet-5-5")
        return value


class BridgeConfig(BaseModel):
    workspace_slug: str
    project: ProjectConfig = Field(default_factory=ProjectConfig)
    teams: list[Team]
    categories: list[Category] = Field(default_factory=list)
    # de menor a mayor; vacío desactiva los tiempos
    estimates: list[Estimate] = Field(default_factory=list)
    # de más fácil a más difícil; vacío desactiva la dificultad
    difficulties: list[Difficulty] = Field(default_factory=list)
    rules: list[Rule] = Field(default_factory=list)
    default_team: str
    default_priority: Priority = "medium"
    default_estimate: str | None = None
    default_difficulty: int | None = None
    quick_tasks: QuickTasks | None = None
    auto_assign: bool = True
    comment_on_triage: bool = True
    notifications: Notifications = Field(default_factory=Notifications)
    ai: AIConfig = Field(default_factory=AIConfig)
    work_hours: WorkHours = Field(default_factory=WorkHours)
    # cada una de estas funciones está apagada si su bloque no está en el yaml
    missing_info: list[MissingInfo] = Field(default_factory=list)
    duplicates: Duplicates | None = None
    guides: list[Guide] = Field(default_factory=list)
    solved_cases: SolvedCases | None = None
    reminders: dict[Priority, ReminderSteps] = Field(default_factory=dict)
    waiting: Waiting | None = None
    health: Health | None = None
    weekly_report: WeeklyReport | None = None
    daily_summary: DailySummary | None = None
    learning: Learning | None = None
    form: FormConfig | None = None
    dashboard: Dashboard | None = None
    board: Board | None = None
    solution: Solution | None = None
    recurring: list[RecurringTicket] = Field(default_factory=list)
    quick_replies: list[QuickReply] = Field(default_factory=list)
    inbound: list[InboundSource] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_references(self) -> BridgeConfig:
        team_keys = {t.key for t in self.teams}
        category_keys = {c.key for c in self.categories}
        if len(team_keys) != len(self.teams):
            raise ValueError("team keys must be unique")
        if self.default_team not in team_keys:
            raise ValueError(f"default_team '{self.default_team}' is not a team key")
        if len({s.name for s in self.inbound}) != len(self.inbound):
            raise ValueError("inbound names must be unique")
        if len({r.name for r in self.recurring}) != len(self.recurring):
            raise ValueError("recurring names must be unique")
        if len({r.title for r in self.quick_replies}) != len(self.quick_replies):
            raise ValueError("quick reply titles must be unique")
        for recurring in self.recurring:
            if recurring.team and recurring.team not in team_keys:
                raise ValueError(f"recurring '{recurring.name}' references unknown team '{recurring.team}'")
        for rule in self.rules:
            if rule.team and rule.team not in team_keys:
                raise ValueError(f"rule references unknown team '{rule.team}'")
            if rule.category and rule.category not in category_keys:
                raise ValueError(f"rule references unknown category '{rule.category}'")
        for block in [*self.missing_info, *([self.duplicates] if self.duplicates else [])]:
            for key in block.categories:
                if key not in category_keys:
                    raise ValueError(f"unknown category '{key}'")
        estimate_keys = {e.key for e in self.estimates}
        if len(estimate_keys) != len(self.estimates):
            raise ValueError("estimate keys must be unique")
        used = [self.default_estimate, *(c.estimate for c in self.categories), *(r.estimate for r in self.rules)]
        if self.quick_tasks:
            used.append(self.quick_tasks.max_estimate)
        for key in used:
            if key and key not in estimate_keys:
                raise ValueError(f"unknown estimate '{key}'")
        levels = {d.level for d in self.difficulties}
        if len(levels) != len(self.difficulties):
            raise ValueError("difficulty levels must be unique")
        for level in [
            self.default_difficulty,
            *(c.difficulty for c in self.categories),
            *(r.difficulty for r in self.rules),
        ]:
            if level is not None and level not in levels:
                raise ValueError(f"unknown difficulty '{level}'")
        return self

    @property
    def alert_labels(self) -> list[AlertLabel]:
        telegram = self.notifications.kind == "telegram"
        used = [
            (self.missing_info, MISSING_INFO_LABEL),
            (self.reminders, FORGOTTEN_LABEL),
            (telegram, STUCK_LABEL),
            (self.waiting, WAITING_LABEL),
        ]
        return [label for feature, label in used if feature]

    def team(self, key: str) -> Team:
        return next(t for t in self.teams if t.key == key)

    def category(self, key: str) -> Category:
        return next(c for c in self.categories if c.key == key)

    def estimate(self, key: str) -> Estimate:
        return next(e for e in self.estimates if e.key == key)

    def difficulty(self, level: int) -> Difficulty:
        return next(d for d in self.difficulties if d.level == level)


class Settings(BaseModel):
    """valores que vienen del entorno (claves secretas y urls)."""

    plane_base_url: str
    plane_api_key: str
    # dónde guarda plane los archivos, visto desde este servicio. vacío: la dirección que diga plane
    plane_upload_url: str = ""
    webhook_secret: str = ""
    chat_webhook_url: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    # la clave de cada sistema que puede crear tickets, por nombre
    inbound_keys: dict[str, str] = Field(default_factory=dict)
    config_path: str = "config.yaml"
    # contraseña de la pantalla /admin. vacía: la pantalla no existe
    admin_password: str = ""
    # la memoria del servicio: qué decidió en cada ticket y qué palabras aprendió
    db_path: str = "bridge.db"
    # la contraseña del servidor de opencode, para el botón "pedir solución"
    opencode_password: str = ""

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            plane_base_url=os.environ.get("PLANE_BASE_URL", "http://localhost").rstrip("/"),
            plane_api_key=os.environ.get("PLANE_API_KEY", ""),
            plane_upload_url=os.environ.get("PLANE_UPLOAD_URL", ""),
            webhook_secret=os.environ.get("PLANE_WEBHOOK_SECRET", ""),
            chat_webhook_url=os.environ.get("CHAT_WEBHOOK_URL", ""),
            telegram_bot_token=os.environ.get("TELEGRAM_BOT_TOKEN", ""),
            telegram_chat_id=os.environ.get("TELEGRAM_CHAT_ID", ""),
            # INBOUND_MI_TIENDA_KEY es la clave de la entrada "mi-tienda"
            inbound_keys={
                match[1].lower().replace("_", "-"): value
                for variable, value in os.environ.items()
                if value and (match := re.fullmatch(r"INBOUND_(\w+)_KEY", variable))
            },
            config_path=os.environ.get("BRIDGE_CONFIG", "config.yaml"),
            admin_password=os.environ.get("ADMIN_PASSWORD", ""),
            db_path=os.environ.get("BRIDGE_DB", "bridge.db"),
            opencode_password=os.environ.get("OPENCODE_PASSWORD", ""),
        )


def load_config(path: str | Path) -> BridgeConfig:
    with open(path, encoding="utf-8") as fh:
        return BridgeConfig.model_validate(yaml.safe_load(fh))
