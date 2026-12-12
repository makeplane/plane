# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Demo data for trying out the dashboards and reports: ``manage.py seed_demo_data``.

Three projects with a module tree, work and sub-work items, estimates and logged time, all dated inside
the last ``DEMO_DAYS`` days. Everything goes into new projects; nothing that already exists is changed.
The module profiles are chosen so that each verdict and each state of the dashboard widgets appears.
On top come teams, cost and categories attributes and hourly rates (``seed_demo_extras``), which can also be
added to demo projects that are already there.
"""

# Python imports
import random
from datetime import timedelta
from decimal import Decimal
from typing import NamedTuple, Optional
from uuid import uuid4

# Django imports
from django.db import transaction
from django.db.models import Sum

# Module imports
from plane.db.models import (
    DEFAULT_STATES,
    Estimate,
    EstimatePoint,
    Issue,
    IssueAssignee,
    IssueEstimateValue,
    IssueSpendValue,
    IssueWorklog,
    MemberHourlyRate,
    Module,
    ModuleIssue,
    Project,
    ProjectIdentifier,
    ProjectMember,
    State,
    Team,
    TeamMember,
    User,
    WorkspaceMember,
)

DEMO_DAYS = 120
PEOPLE = ("sara", "ali", "neda", "reza", "mina")
OPEN_GROUPS = ("backlog", "unstarted", "started")
PRIORITIES = (("none", 25), ("low", 25), ("medium", 25), ("high", 18), ("urgent", 7))
VERBS = ("Design", "Build", "Fix", "Review", "Document", "Test", "Refactor", "Ship", "Research", "Polish")
# logged time as a share of a time estimate: under, within the 20% allowance, and over
EFFORT = (0.6, 0.7, 0.9, 1.0, 1.0, 1.1, 1.15, 1.4, 1.8)
# members by position in PEOPLE; None is the workspace owner. One person works in two teams.
TEAMS = {"Demo Backend": ("sara", "ali", "neda"), "Demo Frontend": ("reza", "mina", None), "Demo QA": ("neda", "mina")}
CATEGORIES = ("Feature", "Bug", "Chore")
# rial amounts; rates per hour, in the order the demo people and then
# the owner are given them
RATES = tuple(Decimal(amount) for amount in ("1.5", "1.8", "2", "2.2", "2.6", "3"))
COST_VALUES = ("2", "5", "10", "20", "40")
# how many days overdue the loose open items are, covering the three age buckets
OVERDUE_AGES = (2, 5, 8, 20, 31, 55)


class Profile(NamedTuple):
    done: int
    # how many days ago the finished items were finished
    done_ago: tuple
    open: int


PROFILES = {
    "on_track": Profile(14, (1, 28), 5),
    "late": Profile(6, (12, 40), 5),
    "over_pace": Profile(2, (8, 22), 14),
    "stalled": Profile(3, (35, 45), 6),
    "done": Profile(10, (40, 70), 0),
    "undated": Profile(3, (20, 80), 5),
    "upcoming": Profile(0, (0, 0), 6),
}


class Part(NamedTuple):
    name: str
    level: str = "feature"
    parent: Optional[str] = None
    status: str = "in-progress"
    # days from today; negative is the past, None is no date
    start: Optional[int] = None
    due: Optional[int] = None
    profile: Optional[str] = None
    archived: bool = False


class Plan(NamedTuple):
    name: str
    identifier: str
    estimate: Optional[str]
    loose: int
    modules: tuple


PLANS = (
    Plan(
        "Demo Platform",
        "DPLT",
        "time",
        40,
        (
            Part("Checkout revamp", "epic", start=-90, due=-3),
            Part("Payment flow", "story", "Checkout revamp", start=-80, due=12),
            Part("Card payments", parent="Payment flow", start=-60, due=12, profile="over_pace"),
            Part("Wallet", parent="Payment flow", start=-75, due=-9, profile="late"),
            Part("Cart experience", "story", "Checkout revamp", start=-70, due=40),
            Part("Cart sync", parent="Cart experience", start=-45, due=40, profile="on_track"),
            Part("Coupons", parent="Cart experience", start=-50, due=20, profile="stalled"),
            Part("Self-service portal", "epic", status="planned", start=-20, due=60),
            Part("Account area", "story", "Self-service portal", start=-20, due=45),
            Part("Profile settings", parent="Account area", start=-20, due=45, profile="on_track"),
            Part("Billing history", parent="Account area", status="planned", start=10, due=45, profile="upcoming"),
            Part("Legacy cleanup", status="completed", start=-115, due=-40, profile="done"),
            Part("Platform ideas", status="backlog", profile="undated"),
            Part("Old importer", status="cancelled", start=-110, due=-60, profile="undated", archived=True),
        ),
    ),
    Plan(
        "Demo Mobile",
        "DMOB",
        "points",
        40,
        (
            Part("Onboarding", start=-95, due=-35, profile="late"),
            Part("Offline mode", start=-40, due=10, profile="over_pace"),
            Part("Push notifications", start=-35, due=30, profile="on_track"),
            Part("Dark theme", status="completed", start=-100, due=-45, profile="done"),
            Part("Accessibility", status="planned", start=-48, due=25, profile="stalled"),
            Part("Wishlist", status="backlog", profile="undated"),
        ),
    ),
    # no estimate attribute: its estimate figures stay empty
    Plan(
        "Demo Support",
        "DSUP",
        None,
        60,
        (
            Part("Knowledge base", start=-55, due=35, profile="on_track"),
            Part("Help desk migration", status="paused", start=-65, due=8, profile="stalled"),
        ),
    ),
)

POINT_VALUES = {"time": ("1", "2", "4", "8", "16"), "points": ("1", "2", "3", "5", "8")}


class Spec(NamedTuple):
    """A work item to be made; ages are days before now, ``due_in`` is days after today."""

    group: str
    created_ago: int
    done_ago: Optional[int]
    due_in: Optional[int]


def _module_specs(rng, part: Part) -> list:
    profile = PROFILES[part.profile]
    specs = []
    for _ in range(profile.done):
        done_ago = rng.randint(*profile.done_ago)
        created_ago = min(done_ago + rng.randint(3, 45), DEMO_DAYS - 1)
        due_in = -done_ago + rng.randint(-6, 10) if rng.random() < 0.8 else None
        specs.append(Spec("completed", created_ago, done_ago, due_in))
    for _ in range(profile.open):
        group = rng.choice(OPEN_GROUPS[:2] if part.profile == "upcoming" else OPEN_GROUPS)
        specs.append(Spec(group, rng.randint(2, 60), None, part.due if rng.random() < 0.8 else None))
    return specs


def _loose_specs(rng, count: int) -> list:
    """Work outside any module, created evenly over the whole period so that no week is empty."""
    specs = []
    for index in range(count):
        created_ago = index * (DEMO_DAYS - 2) // (count - 1)
        roll = rng.random()
        if roll < 0.65:
            done_ago = max(created_ago - rng.randint(0, 20), 0)
            due_in = -done_ago + rng.randint(-6, 10) if rng.random() < 0.8 else None
            specs.append(Spec("completed", created_ago, done_ago, due_in))
        elif roll < 0.73:
            specs.append(Spec("cancelled", created_ago, None, None))
        else:
            due_in = rng.randint(3, 40) if rng.random() < 0.5 else None
            specs.append(Spec(rng.choice(OPEN_GROUPS), created_ago, None, due_in))
    for overdue in OVERDUE_AGES:
        specs.append(Spec("started", min(overdue + rng.randint(5, 30), DEMO_DAYS - 1), None, -overdue))
    return specs


def _child_specs(rng, parent: Spec) -> list:
    """Sub-work items that agree with their parent: finished before it, or still open with it."""
    children = []
    for _ in range(rng.randint(2, 3)):
        newest = parent.done_ago or 0
        created_ago = max(parent.created_ago - rng.randint(0, 2), newest)
        done_ago = None
        if parent.group == "completed":
            done_ago = min(parent.done_ago + rng.randint(0, 2), created_ago)
        children.append(Spec(parent.group, created_ago, done_ago, parent.due_in))
    return children


class _ProjectSeeder:
    """Writes one demo project; ``counts`` collects what was made."""

    def __init__(self, plan: Plan, workspace, owner, people: list, now, rng, counts: dict):
        self.plan, self.owner, self.people = plan, owner, people
        self.now, self.today, self.rng, self.counts = now, now.date(), rng, counts
        self.project = Project.objects.create(
            name=plan.name,
            identifier=plan.identifier,
            workspace=workspace,
            module_view=True,
            module_epic_enabled=any(part.level == "epic" for part in plan.modules),
            module_story_enabled=any(part.level == "story" for part in plan.modules),
            is_time_tracking_enabled=True,
        )
        self.scope = {"project": self.project, "workspace": workspace}
        ProjectIdentifier.objects.create(name=plan.identifier, **self.scope)
        ProjectMember.objects.create(member=owner, role=20, **self.scope)
        for person in people:
            ProjectMember.objects.create(member=person, role=15, **self.scope)
        self.states = {
            state["group"]: State.objects.create(
                name=state["name"],
                color=state["color"],
                sequence=state["sequence"],
                group=state["group"],
                default=state.get("default", False),
                **self.scope,
            )
            for state in DEFAULT_STATES
            if state["group"] != "triage"
        }
        self.estimate, self.points = None, []
        if plan.estimate:
            self._add_estimate(plan.estimate)

    def _add_estimate(self, kind: str):
        self.estimate = Estimate.objects.create(
            name=f"Demo {kind}",
            type=kind,
            time_unit="hour" if kind == "time" else "",
            last_used=True,
            **self.scope,
        )
        self.points = [
            EstimatePoint.objects.create(estimate=self.estimate, key=key, value=value, **self.scope)
            for key, value in enumerate(POINT_VALUES[kind], start=1)
        ]
        Project.objects.filter(pk=self.project.pk).update(estimate=self.estimate)

    def _moment(self, days_ago: int, hours: tuple):
        return self.now - timedelta(days=days_ago, hours=self.rng.randint(*hours))

    def item(self, name: str, spec: Spec, parent=None):
        rng = self.rng
        point_index = rng.randrange(len(self.points)) if self.points and rng.random() < 0.85 else None
        issue = Issue.objects.create(
            name=name,
            parent=parent,
            state=self.states[spec.group],
            priority=rng.choices([name for name, _ in PRIORITIES], [weight for _, weight in PRIORITIES])[0],
            target_date=None if spec.due_in is None else self.today + timedelta(days=spec.due_in),
            estimate_point=None if point_index is None else self.points[point_index],
            **self.scope,
        )
        # the older hour range for creation keeps it before a completion on the same day
        created = self._moment(spec.created_ago, (4, 10))
        completed = None if spec.done_ago is None else self._moment(spec.done_ago, (0, 3))
        Issue.objects.filter(pk=issue.pk).update(
            created_at=created, updated_at=completed or created, completed_at=completed, created_by=self.owner
        )
        self.counts["work_items"] += 1
        self.counts["sub_items"] += parent is not None

        assignees = self._assign(issue)
        if assignees and spec.group in ("completed", "started") and rng.random() < 0.8:
            self._spend(issue, assignees[0], point_index, completed)
        return issue

    def _assign(self, issue) -> list:
        roll = self.rng.random()
        count = 0 if roll < 0.12 else 2 if roll > 0.85 else 1
        assignees = self.rng.sample([self.owner, *self.people], count)
        for user in assignees:
            IssueAssignee.objects.create(issue=issue, assignee=user, **self.scope)
        return assignees

    def _spend(self, issue, user, point_index, completed):
        """Logged time for the work, and for a points estimate the points it turned out to be."""
        rng = self.rng
        planned = float(self.points[point_index].value) if point_index is not None else rng.randint(1, 6)
        hours = planned * rng.choice(EFFORT) if self.plan.estimate == "time" else rng.randint(1, 6)
        seconds = int(hours * 3600)
        end = completed or self.now - timedelta(hours=1)
        log = IssueWorklog.objects.create(
            issue=issue,
            user=user,
            start_time=end - timedelta(seconds=seconds),
            end_time=end,
            duration_seconds=seconds,
            **self.scope,
        )
        IssueWorklog.objects.filter(pk=log.pk).update(created_at=end)
        if self.plan.estimate == "points" and point_index is not None and completed:
            spent = min(max(point_index + rng.choice((-1, 0, 0, 0, 1)), 0), len(self.points) - 1)
            IssueSpendValue.objects.create(
                issue=issue, estimate=self.estimate, estimate_point=self.points[spent], **self.scope
            )

    def modules(self) -> dict:
        made = {}
        for part in self.plan.modules:
            module = Module.objects.create(
                name=part.name,
                level=part.level,
                parent=made.get(part.parent),
                status=part.status,
                start_date=None if part.start is None else self.today + timedelta(days=part.start),
                target_date=None if part.due is None else self.today + timedelta(days=part.due),
                lead=self.rng.choice(self.people),
                archived_at=self.now if part.archived else None,
                **self.scope,
            )
            made[part.name] = module
            self.counts["modules"] += 1
        return made

    def build(self):
        modules = self.modules()
        for part in self.plan.modules:
            if part.profile is None:
                continue
            for index, spec in enumerate(_module_specs(self.rng, part)):
                issue = self.item(f"{self.rng.choice(VERBS)} {part.name.lower()} #{index + 1}", spec)
                ModuleIssue.objects.create(module=modules[part.name], issue=issue, **self.scope)
                # sub-work items take no module of their own and so count in their parent's
                if index % 4 == 0:
                    self._children(issue, spec)

        # open sub-work items of loose work can sit in the backlog module without changing any verdict
        backlog = next((modules[part.name] for part in self.plan.modules if part.status == "backlog"), None)
        for index, spec in enumerate(_loose_specs(self.rng, self.plan.loose)):
            issue = self.item(f"{self.rng.choice(VERBS)} support request #{index + 1}", spec)
            if index % 5 != 0:
                continue
            for child in self._children(issue, spec):
                if backlog and spec.group in OPEN_GROUPS and self.rng.random() < 0.5:
                    ModuleIssue.objects.create(module=backlog, issue=child, **self.scope)

    def _children(self, issue, spec: Spec) -> list:
        return [
            self.item(f"{issue.name} - step {step}", child, parent=issue)
            for step, child in enumerate(_child_specs(self.rng, spec), start=1)
        ]


def _demo_people(workspace) -> list:
    """The demo members: they have no password, so nobody can sign in as them."""
    people = []
    for name in PEOPLE:
        email = f"{name}.demo@example.test"
        user = User.objects.filter(email=email).first()
        if user is None:
            user = User(email=email, username=uuid4().hex, display_name=f"{name}.demo", first_name=name.title())
            user.set_unusable_password()
            user.is_password_autoset = True
            user.save()
        WorkspaceMember.objects.get_or_create(workspace=workspace, member=user, defaults={"role": 15})
        people.append(user)
    return people


def _add_rates(workspace, users: list, now) -> None:
    for user, amount in zip(users, RATES):
        if not MemberHourlyRate.objects.filter(workspace=workspace, member=user).exists():
            MemberHourlyRate.objects.create(
                workspace=workspace,
                member=user,
                amount=amount,
                currency="IRR",
                # before the oldest time log
                effective_from=now.date() - timedelta(days=DEMO_DAYS + 30),
            )


def _add_attribute(project, kind: str, values: tuple, **fields):
    """The new attribute with its points, or None when the project already uses one of that type."""
    if Estimate.objects.filter(project=project, type=kind, last_used=True).exists():
        return None
    scope = {"project": project, "workspace": project.workspace}
    estimate = Estimate.objects.create(name=f"Demo {kind}", type=kind, last_used=True, **fields, **scope)
    points = [
        EstimatePoint.objects.create(estimate=estimate, key=key, value=value, **scope)
        for key, value in enumerate(values, start=1)
    ]
    return estimate, points


def _give_values(project, estimate, picks: dict) -> None:
    IssueEstimateValue.objects.bulk_create(
        [
            IssueEstimateValue(
                issue_id=issue_id,
                estimate=estimate,
                estimate_point=point,
                project=project,
                workspace=project.workspace,
            )
            for issue_id, point in picks.items()
        ]
    )


def _add_cost_and_categories(project, rng) -> None:
    """Both are extra attributes: the project keeps its primary estimate."""
    issue_ids = list(Issue.objects.filter(project=project).order_by("sequence_id").values_list("id", flat=True))
    made = _add_attribute(project, "categories", CATEGORIES)
    if made:
        estimate, points = made
        _give_values(project, estimate, {issue_id: rng.choice(points) for issue_id in issue_ids if rng.random() < 0.9})
    made = _add_attribute(project, "cost", COST_VALUES, currency="IRR")
    if made:
        estimate, points = made
        logged = dict(
            IssueWorklog.objects.filter(issue_id__in=issue_ids)
            .values_list("issue_id")
            .annotate(total=Sum("duration_seconds"))
        )
        middle = sum(RATES) / len(RATES)
        picks = {}
        for issue_id in issue_ids:
            if issue_id not in logged or rng.random() > 0.9:
                continue
            # an estimate near what the work cost, sometimes well over or under it
            guess = middle * logged[issue_id] / 3600 * Decimal(str(rng.choice(EFFORT)))
            picks[issue_id] = min(points, key=lambda point: abs(Decimal(point.value) - guess))
        _give_values(project, estimate, picks)


def seed_demo_extras(workspace, owner, now, seed: int = 7) -> None:
    """Add what the team dashboard needs. Safe to run again, also over demo projects that are already there."""
    rng = random.Random(seed)
    with transaction.atomic():
        demo_people = _demo_people(workspace)
        people = {person.display_name.split(".")[0]: person for person in demo_people}
        for name, members in TEAMS.items():
            team, _ = Team.objects.get_or_create(workspace=workspace, name=name)
            for member in members:
                TeamMember.objects.get_or_create(team=team, member=people[member] if member else owner)
        _add_rates(workspace, [*demo_people, owner], now)
        estimated = [plan for plan in PLANS if plan.estimate]
        for plan in estimated:
            project = Project.objects.filter(workspace=workspace, identifier=plan.identifier, name=plan.name).first()
            if project:
                _add_cost_and_categories(project, rng)


def seed_demo_data(workspace, owner, now, seed: int = 7) -> dict:
    """Create the demo projects in the workspace and return what was made.

    Raises ValueError when any of them is there already, so a second run never doubles the figures.
    """
    identifiers = [plan.identifier for plan in PLANS]
    if Project.objects.filter(workspace=workspace, identifier__in=identifiers).exists():
        raise ValueError(f"The demo projects ({', '.join(identifiers)}) already exist in this workspace.")

    rng = random.Random(seed)
    counts = {"projects": 0, "modules": 0, "work_items": 0, "sub_items": 0, "people": len(PEOPLE)}
    with transaction.atomic():
        people = _demo_people(workspace)
        for plan in PLANS:
            _ProjectSeeder(plan, workspace, owner, people, now, rng, counts).build()
            counts["projects"] += 1
        seed_demo_extras(workspace, owner, now, seed)
    return counts
