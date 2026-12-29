# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import logging

# Django imports
from django.utils import timezone
from django.apps import apps
from django.conf import settings
from django.db import models, transaction
from django.db.models.fields.related import OneToOneRel


# Third party imports
from celery import shared_task

logger = logging.getLogger("plane.worker")

# Work items the purge removes in one transaction
PURGE_BATCH_SIZE = 500


@shared_task
def soft_delete_related_objects(app_label, model_name, instance_pk, using=None, sub_issues_created_by=None):
    """
    Soft delete related objects for a given model instance

    With ``sub_issues_created_by`` (a user id), only the sub-work items and drafts that user created
    are deleted; the others are detached from their parent.
    """
    # Get the model class using app registry
    model_class = apps.get_model(app_label, model_name)

    # Get the instance using all_objects to ensure we can get even if it's already soft deleted
    try:
        instance = model_class.all_objects.get(pk=instance_pk)
    except model_class.DoesNotExist:
        return

    # Get all related fields that are reverse relationships
    all_related = [
        f for f in instance._meta.get_fields() if (f.one_to_many or f.one_to_one) and f.auto_created and not f.concrete
    ]

    # Handle each related field. The saves only write the deletion: without a current user a full save clears created_by
    for relation in all_related:
        related_name = relation.get_accessor_name()

        # Skip if the relation doesn't exist
        if not hasattr(instance, related_name):
            continue

        # Get the on_delete behavior name
        on_delete_name = relation.on_delete.__name__ if hasattr(relation.on_delete, "__name__") else ""

        if on_delete_name == "DO_NOTHING":
            continue

        elif on_delete_name == "SET_NULL":
            # Handle SET_NULL relationships
            if isinstance(relation, OneToOneRel):
                # For OneToOne relationships
                related_obj = getattr(instance, related_name, None)
                if related_obj and isinstance(related_obj, models.Model):
                    setattr(related_obj, relation.remote_field.name, None)
                    related_obj.save(update_fields=[relation.remote_field.name])
            else:
                # For other relationships
                related_queryset = getattr(instance, related_name).all()
                related_queryset.update(**{relation.remote_field.name: None})

        else:
            # Handle CASCADE and other delete behaviors
            try:
                if relation.one_to_one:
                    # Handle OneToOne relationships
                    related_obj = getattr(instance, related_name, None)
                    if related_obj:
                        if hasattr(related_obj, "deleted_at"):
                            if not related_obj.deleted_at:
                                related_obj.deleted_at = timezone.now()
                                related_obj.save(update_fields=["deleted_at", "updated_at"])
                                # Recursively handle related objects
                                soft_delete_related_objects(
                                    related_obj._meta.app_label,
                                    related_obj._meta.model_name,
                                    related_obj.pk,
                                    using,
                                    sub_issues_created_by,
                                )
                else:
                    # Handle other relationships
                    related_queryset = getattr(instance, related_name)(manager="objects").all()

                    # Applied to the tree as it is when this task runs
                    if sub_issues_created_by and related_name in ("parent_issue", "draft_parent_issue"):
                        related_queryset.exclude(created_by_id=sub_issues_created_by).update(
                            parent=None, updated_at=timezone.now()
                        )
                        related_queryset = related_queryset.filter(created_by_id=sub_issues_created_by)

                    for related_obj in related_queryset:
                        if hasattr(related_obj, "deleted_at"):
                            if not related_obj.deleted_at:
                                related_obj.deleted_at = timezone.now()
                                related_obj.save(update_fields=["deleted_at", "updated_at"])
                                # Recursively handle related objects
                                soft_delete_related_objects(
                                    related_obj._meta.app_label,
                                    related_obj._meta.model_name,
                                    related_obj.pk,
                                    using,
                                    sub_issues_created_by,
                                )
            except Exception as e:
                # Log the error (with traceback) and continue with the remaining relations
                logger.exception("Error handling relation %s: %s", related_name, e)
                continue

    # Finally, soft delete the instance itself if it hasn't been deleted yet
    if hasattr(instance, "deleted_at") and not instance.deleted_at:
        instance.deleted_at = timezone.now()
        instance.save(update_fields=["deleted_at", "updated_at"])


# @shared_task
def restore_related_objects(app_label, model_name, instance_pk, using=None):
    pass


def _purge_with_work_items(model, cutoff, *lookups, batch_size=1):
    """Permanently delete the expired rows of ``model`` and the work items that go with them.

    ``lookups`` lead from a work item to the ``model`` row it goes with. Deleting a work item row also deletes
    the work items and drafts under it, so those that do not go themselves are detached first.
    """
    from plane.db.models import DraftIssue, Issue

    expired = list(model.all_objects.filter(deleted_at__lt=cutoff).values_list("pk", flat=True))
    for start in range(0, len(expired), batch_size):
        # A save that puts a work item under a locked row waits for this transaction, then fails its foreign key check
        with transaction.atomic():
            # Checked again under the lock: a row restored since it was listed stays, with everything under it
            batch = list(
                model.all_objects.select_for_update()
                .filter(pk__in=expired[start : start + batch_size], deleted_at__lt=cutoff)
                .values_list("pk", flat=True)
            )
            for lookup in lookups:
                parents = Issue.all_objects.filter(**{f"{lookup}__in": batch})
                list(parents.select_for_update().values_list("pk"))
                for child_model in (Issue, DraftIssue):
                    children = child_model.all_objects.filter(parent__in=parents)
                    children.exclude(**{f"{lookups[0]}__in": batch}).update(parent=None, updated_at=timezone.now())
            model.all_objects.filter(pk__in=batch).delete()


@shared_task
def hard_delete():
    from plane.db.models import (
        Workspace,
        Project,
        Cycle,
        Module,
        Issue,
        Page,
        IssueView,
        Label,
        State,
        IssueActivity,
        IssueComment,
        IssueLink,
        IssueReaction,
        UserFavorite,
        ModuleIssue,
        CycleIssue,
        Estimate,
        EstimatePoint,
    )

    # One cutoff for the whole run, so nothing becomes due between two of the deletes
    cutoff = timezone.now() - timezone.timedelta(days=settings.HARD_DELETE_AFTER_DAYS)

    # check delete workspace
    _purge_with_work_items(Workspace, cutoff, "workspace", "state__workspace")

    # check delete project
    _purge_with_work_items(Project, cutoff, "project", "state__project")

    # check delete cycle
    _ = Cycle.all_objects.filter(deleted_at__lt=cutoff).delete()

    # check delete module
    _ = Module.all_objects.filter(deleted_at__lt=cutoff).delete()

    # check delete issue
    _purge_with_work_items(Issue, cutoff, "pk", batch_size=PURGE_BATCH_SIZE)

    # check delete page
    _ = Page.all_objects.filter(deleted_at__lt=cutoff).delete()

    # check delete view
    _ = IssueView.all_objects.filter(deleted_at__lt=cutoff).delete()

    # check delete label
    _ = Label.all_objects.filter(deleted_at__lt=cutoff).delete()

    # check delete state
    _purge_with_work_items(State, cutoff, "state")

    _ = IssueActivity.all_objects.filter(deleted_at__lt=cutoff).delete()

    _ = IssueComment.all_objects.filter(deleted_at__lt=cutoff).delete()

    _ = IssueLink.all_objects.filter(deleted_at__lt=cutoff).delete()

    _ = IssueReaction.all_objects.filter(deleted_at__lt=cutoff).delete()

    _ = UserFavorite.all_objects.filter(deleted_at__lt=cutoff).delete()

    _ = ModuleIssue.all_objects.filter(deleted_at__lt=cutoff).delete()

    _ = CycleIssue.all_objects.filter(deleted_at__lt=cutoff).delete()

    _ = Estimate.all_objects.filter(deleted_at__lt=cutoff).delete()

    _ = EstimatePoint.all_objects.filter(deleted_at__lt=cutoff).delete()

    # at last, check for every thing which ever is left and delete it
    # Get all Django models
    all_models = apps.get_models()

    # Iterate through all models
    for model in all_models:
        # Check if the model has a 'deleted_at' field
        if hasattr(model, "deleted_at"):
            # Get all instances where 'deleted_at' is greater than 30 days ago
            _ = model.all_objects.filter(deleted_at__lt=cutoff).delete()

    return
