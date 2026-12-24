"""State rollup: pure rules, plus the walk that applies them to work items."""

import json
import logging

from crum import get_current_user
from django.utils import timezone

from plane.billing.services.entitlements import state_rollup_enabled
from plane.events.context import event_context
from plane.db.models import Issue, Module, ModuleIssue, State
from plane.utils.error_codes import ERROR_CODES
from plane.utils.issue_blocking import blocked_from_group

logger = logging.getLogger("plane.worker")

DONE_GROUPS: frozenset[str] = frozenset({"completed"})

_IGNORED_GROUPS = frozenset({"cancelled", "triage"})
_OPEN_RANK = {"backlog": 0, "unstarted": 1, "started": 2}


def issue_target(child_groups: list[str], current_group: str) -> str | None:
    """Return the state group the parent should move to, or None to leave it."""
    children = [g for g in child_groups if g not in _IGNORED_GROUPS]
    if not children:
        return None
    if current_group in _IGNORED_GROUPS:
        return None

    current_done = current_group in DONE_GROUPS
    open_children = [g for g in children if g not in DONE_GROUPS]

    if not open_children:
        return None if current_done else "completed"

    if current_done:
        return "started" if "started" in open_children else "unstarted"

    best = max(open_children, key=lambda g: _OPEN_RANK.get(g, -1))
    if _OPEN_RANK.get(best, -1) > _OPEN_RANK.get(current_group, -1):
        return best
    return None


def module_target(child_done: list[bool], current_status: str) -> str | None:
    """Return the status the module should move to, or None to leave it."""
    if not child_done:
        return None
    if all(child_done):
        return None if current_status == "completed" else "completed"
    if current_status == "completed":
        return "in-progress"
    return None


def _recompute_issue(issue) -> bool:
    """Move one parent work item to the state its children call for. True when it changed."""
    child_groups = list(Issue.issue_objects.filter(parent_id=issue.pk).values_list("state__group", flat=True))
    current_group = issue.state.group if issue.state_id else "backlog"
    target_group = issue_target(child_groups, current_group)
    if target_group is None:
        return False
    # a work item waiting on an open blocker stays where it is, as a manual move would be refused
    if str(issue.pk) in blocked_from_group([issue.pk], target_group, issue.workspace):
        return False

    target = (
        State.objects.filter(project_id=issue.project_id, group=target_group).order_by("-default", "sequence").first()
    )
    if target is None:
        logger.warning(
            "state_rollup: project %s has no %s state, work item %s left as is",
            issue.project_id,
            target_group,
            issue.pk,
        )
        return False

    old_state_id = issue.state_id
    now = timezone.now()
    # labelled apart from the engine's own writes: rules do react to a parent moved this way
    with event_context(origin="rollup"):
        Issue.objects.filter(pk=issue.pk).update(
            state=target,
            completed_at=now if target_group in DONE_GROUPS else None,
            updated_at=now,
        )
    _record_activity(issue, old_state_id, target)
    return True


def _record_activity(issue, old_state_id, new_state) -> None:
    """Write the history entry for an automatic state change, marked as automation."""
    # imported here: the activity module reaches the serializers, which import this module
    from plane.bgtasks.issue_activities_task import issue_activity

    user = get_current_user()
    if user is not None and user.is_authenticated:
        actor_id = user.pk
    else:
        # the walk loads each item with its project, so this costs no query per item
        actor_id = issue.project.created_by_id
    issue_activity.delay(
        type="issue.activity.updated",
        requested_data=json.dumps({"state": str(new_state.id), "automation": True}),
        actor_id=str(actor_id) if actor_id else None,
        issue_id=str(issue.pk),
        project_id=str(issue.project_id),
        current_instance=json.dumps({"state": str(old_state_id) if old_state_id else None}),
        subscriber=False,
        epoch=int(timezone.now().timestamp()),
        notification=True,
    )


def propagate_from_issue(issue_id) -> None:
    """Walk the ancestors of a work item upward, stopping at the first one that does not change."""
    node = Issue.issue_objects.filter(pk=issue_id).select_related("workspace").first()
    if node is None or not state_rollup_enabled(node.workspace):
        return

    seen = {node.pk}
    current_id = node.parent_id
    while current_id is not None and current_id not in seen:
        seen.add(current_id)
        parent = Issue.issue_objects.filter(pk=current_id).select_related("state", "project").first()
        if parent is None or not _recompute_issue(parent):
            return
        _recompute_modules_containing(parent.pk, node.workspace)
        current_id = parent.parent_id


def _recompute_module(module) -> bool:
    """Move one module to the status its work items and child modules call for. True when it changed.

    It has no flag check of its own: its callers check `state_rollup_enabled` first.
    """
    if module.archived_at is not None:
        return False
    member_groups = ModuleIssue.objects.filter(
        module_id=module.pk,
        issue_id__in=Issue.issue_objects.values("pk"),
    ).values_list("issue__state__group", flat=True)
    flags = [group in DONE_GROUPS for group in member_groups if group != "cancelled"]
    child_statuses = Module.objects.filter(parent_id=module.pk, archived_at__isnull=True).values_list(
        "status", flat=True
    )
    flags += [status == "completed" for status in child_statuses if status != "cancelled"]

    target = module_target(flags, module.status)
    if target is None:
        return False
    Module.objects.filter(pk=module.pk).update(status=target, updated_at=timezone.now())
    return True


def propagate_from_module(module_id) -> None:
    """Walk the parent modules upward, stopping at the first one that does not change."""
    node = Module.objects.filter(pk=module_id).select_related("workspace").first()
    if node is None or not state_rollup_enabled(node.workspace):
        return

    seen = {node.pk}
    current_id = node.parent_id
    while current_id is not None and current_id not in seen:
        seen.add(current_id)
        parent = Module.objects.filter(pk=current_id).first()
        if parent is None or not _recompute_module(parent):
            return
        current_id = parent.parent_id


OPEN_SUB_ITEMS_MESSAGE = "This item has open sub-items; it cannot be marked done."
OPEN_MODULE_WORK_MESSAGE = "This module has open work; it cannot be marked completed."


def open_children_rejection_for_issue(instance, new_state) -> dict | None:
    """Error body when a manual move to a done state would leave open sub-work items, else None.

    Applies only to an existing work item whose state group is really changing into a done group,
    and only when the workspace has the rollup enabled.
    """
    if instance is None or instance.pk is None or new_state is None:
        return None
    if new_state.group not in DONE_GROUPS:
        return None
    if not state_rollup_enabled(instance.workspace):
        return None
    if instance.state_id and instance.state.group in DONE_GROUPS:
        return None
    has_open = (
        Issue.issue_objects.filter(parent_id=instance.pk)
        .exclude(state__group__in=["cancelled", "triage"])
        .exclude(state__group__in=DONE_GROUPS)
        .exists()
    )
    if not has_open:
        return None
    return {
        "error_code": [ERROR_CODES["ISSUE_OPEN_SUB_ITEMS"]],
        "state": [OPEN_SUB_ITEMS_MESSAGE],
    }


def open_work_rejection_for_module(instance, new_status) -> dict | None:
    """Error body when a manual move to completed would leave open work in the module, else None.

    Counts the way `_recompute_module` does: live direct member work items that are not done or
    cancelled, plus non-archived child modules that are not completed or cancelled.
    """
    if instance is None or instance.pk is None or new_status != "completed":
        return None
    if instance.status == "completed":
        return None
    if not state_rollup_enabled(instance.workspace):
        return None
    open_members = (
        ModuleIssue.objects.filter(module_id=instance.pk, issue_id__in=Issue.issue_objects.values("pk"))
        .exclude(issue__state__group__in=["cancelled", *DONE_GROUPS])
        .exists()
    )
    open_children = (
        Module.objects.filter(parent_id=instance.pk, archived_at__isnull=True)
        .exclude(status__in=["cancelled", "completed"])
        .exists()
    )
    if not (open_members or open_children):
        return None
    return {
        "error_code": [ERROR_CODES["MODULE_OPEN_WORK"]],
        "status": [OPEN_MODULE_WORK_MESSAGE],
    }


def _recompute_modules_containing(issue_id, workspace=None) -> None:
    """The one place a work item change reaches modules. Checks the flag once, before any module read.

    Callers that hold the work item pass its workspace. Without it the row is read through
    `all_objects`, because a soft deleted or archived work item must still reach its modules.
    """
    if workspace is None:
        issue = Issue.all_objects.filter(pk=issue_id).select_related("workspace").first()
        if issue is None:
            return
        workspace = issue.workspace
    if not state_rollup_enabled(workspace):
        return
    modules = Module.objects.filter(
        pk__in=ModuleIssue.objects.filter(issue_id=issue_id).values("module_id"),
        archived_at__isnull=True,
    )
    for module in modules:
        if _recompute_module(module):
            propagate_from_module(module.pk)


def recompute_issue_and_ancestors(issue_id) -> None:
    """Recompute one work item from its children, then keep walking up while something changes.

    `propagate_from_issue` starts at the parent of the node it is given. A save hook that
    holds only the parent's id (a child that was moved away or soft deleted is no longer
    readable through `issue_objects`) enters here instead.
    """
    node = Issue.issue_objects.filter(pk=issue_id).select_related("workspace", "state", "project").first()
    if node is None or not state_rollup_enabled(node.workspace):
        return
    if _recompute_issue(node):
        _recompute_modules_containing(node.pk, node.workspace)
        propagate_from_issue(node.pk)


def recompute_module_and_ancestors(module_id) -> None:
    """Recompute one module from its members, then keep walking up while something changes."""
    node = Module.objects.filter(pk=module_id).select_related("workspace").first()
    if node is None or not state_rollup_enabled(node.workspace):
        return
    if _recompute_module(node):
        propagate_from_module(node.pk)


def propagate_for_changed_issues(issue_ids) -> None:
    """Entry point for write sites that send no save signal (`.update()`, `bulk_update`, queryset deletes).

    For each work item, recompute the modules that hold it and walk its parent chain. The row is read
    through `all_objects`, so a work item that was just archived or soft deleted still reaches its
    parent and modules. The flag is checked per workspace before anything else is read or written.
    """
    enabled: dict = {}
    for issue_id in dict.fromkeys(issue_ids):
        issue = Issue.all_objects.filter(pk=issue_id).select_related("workspace").first()
        if issue is None:
            continue
        if issue.workspace_id not in enabled:
            enabled[issue.workspace_id] = state_rollup_enabled(issue.workspace)
        if not enabled[issue.workspace_id]:
            continue
        _recompute_modules_containing(issue.pk, issue.workspace)
        if issue.parent_id:
            recompute_issue_and_ancestors(issue.parent_id)


def propagate_for_changed_modules(module_ids) -> None:
    """Entry point for write sites that change what a module holds or that remove a module.

    A live module is recomputed from its members and then its ancestors are walked. A deleted
    module has nothing left to recompute, so its former parent is recomputed instead. The flag is
    checked per workspace before anything else is read or written.
    """
    enabled: dict = {}
    for module_id in dict.fromkeys(module_ids):
        module = Module.all_objects.filter(pk=module_id).select_related("workspace").first()
        if module is None:
            continue
        if module.workspace_id not in enabled:
            enabled[module.workspace_id] = state_rollup_enabled(module.workspace)
        if not enabled[module.workspace_id]:
            continue
        if module.deleted_at is None:
            recompute_module_and_ancestors(module.pk)
        elif module.parent_id:
            recompute_module_and_ancestors(module.parent_id)
