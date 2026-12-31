# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for public Spaces board object-ID scoping.

Regression coverage for WEB-8283.

The public Spaces board write endpoints (``/api/public/anchor/<anchor>/...``)
resolve the ``DeployBoard`` from the URL ``anchor`` but previously trusted the
caller-supplied ``issue_id`` / ``comment_id`` / ``intake_id`` verbatim, without
verifying the target object belonged to that board's project/workspace. Any
authenticated user could therefore write a comment / reaction / vote onto an
arbitrary issue in any project (cross-tenant), and read EXTERNAL comments from a
different project in the same workspace.

The fix binds every caller-supplied object id to the board's project + workspace
before writing, and scopes the comment-list read to the board's project.
"""

import json
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    CommentReaction,
    DeployBoard,
    Intake,
    Issue,
    IssueComment,
    IssueReaction,
    IntakeIssue,
    IssueVote,
    Project,
    ProjectMember,
    ProjectPublicMember,
    State,
    User,
    Workspace,
    WorkspaceMember,
)


# --------------------------------------------------------------------------- #
# URL helpers
# --------------------------------------------------------------------------- #
def comments_url(anchor, issue_id):
    return f"/api/public/anchor/{anchor}/issues/{issue_id}/comments/"


def issue_reactions_url(anchor, issue_id):
    return f"/api/public/anchor/{anchor}/issues/{issue_id}/reactions/"


def comment_reactions_url(anchor, comment_id):
    return f"/api/public/anchor/{anchor}/comments/{comment_id}/reactions/"


def votes_url(anchor, issue_id):
    return f"/api/public/anchor/{anchor}/issues/{issue_id}/votes/"


def intake_issues_url(anchor, intake_id):
    return f"/api/public/anchor/{anchor}/intakes/{intake_id}/intake-issues/"


def comment_detail_url(anchor, issue_id, pk):
    return f"/api/public/anchor/{anchor}/issues/{issue_id}/comments/{pk}/"


def issue_reaction_detail_url(anchor, issue_id, reaction_code):
    return f"/api/public/anchor/{anchor}/issues/{issue_id}/reactions/{reaction_code}/"


def comment_reaction_detail_url(anchor, comment_id, reaction_code):
    return f"/api/public/anchor/{anchor}/comments/{comment_id}/reactions/{reaction_code}/"


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture(autouse=True)
def _no_activity(db):
    """Stub the deferred activity task so writes never touch the broker."""
    with (
        mock.patch("plane.space.views.issue.issue_activity"),
        mock.patch("plane.space.views.intake.issue_activity"),
    ):
        yield


@pytest.fixture
def board(db, workspace, create_user):
    """A published project board (comments/reactions/votes + intake enabled).

    ``create_user`` (session_client) is an active member of this project.
    """
    project = Project.objects.create(
        name="Board Project", identifier="BRD", workspace=workspace, created_by=create_user
    )
    ProjectMember.objects.create(
        project=project, member=create_user, workspace=workspace, role=20, is_active=True
    )
    state = State.objects.create(
        name="Todo", project=project, workspace=workspace, group="backlog", default=True
    )
    issue = Issue.objects.create(
        name="Board Issue", workspace=workspace, project=project, state=state, created_by=create_user
    )
    comment = IssueComment.objects.create(
        issue=issue,
        project=project,
        workspace=workspace,
        comment_html="<p>board external comment</p>",
        access="EXTERNAL",
        created_by=create_user,
        actor=create_user,
    )
    intake = Intake.objects.create(name="Board Intake", project=project, workspace=workspace)
    deploy_board = DeployBoard.objects.create(
        entity_name="project",
        entity_identifier=project.id,
        project=project,
        workspace=workspace,
        is_comments_enabled=True,
        is_reactions_enabled=True,
        is_votes_enabled=True,
        intake=intake,
    )
    return {
        "project": project,
        "issue": issue,
        "comment": comment,
        "intake": intake,
        "anchor": deploy_board.anchor,
    }


@pytest.fixture
def victim(db, workspace, create_user):
    """A *different* project in the SAME workspace, not published on ``board``."""
    project = Project.objects.create(
        name="Victim Project", identifier="VIC", workspace=workspace, created_by=create_user
    )
    state = State.objects.create(
        name="Todo", project=project, workspace=workspace, group="backlog", default=True
    )
    issue = Issue.objects.create(
        name="Victim Issue", workspace=workspace, project=project, state=state, created_by=create_user
    )
    comment = IssueComment.objects.create(
        issue=issue,
        project=project,
        workspace=workspace,
        comment_html="<p>secret external comment</p>",
        access="EXTERNAL",
        created_by=create_user,
        actor=create_user,
    )
    intake = Intake.objects.create(name="Victim Intake", project=project, workspace=workspace)
    return {"project": project, "issue": issue, "comment": comment, "intake": intake}


@pytest.fixture
def victim_other_ws(db, create_user):
    """A project in a DIFFERENT workspace — exercises the workspace_id binding
    (true cross-tenant, matching the advisory's stated impact)."""
    uid = uuid4().hex[:8]
    owner = User.objects.create(email=f"victim-owner-{uid}@plane.so", username=f"victim_owner_{uid}")
    owner.set_password("test-password")
    owner.save()
    other_ws = Workspace.objects.create(name="Other WS", owner=owner, slug=f"other-ws-{uid}")
    WorkspaceMember.objects.create(workspace=other_ws, member=owner, role=20)
    project = Project.objects.create(
        name="Other WS Project", identifier="OWP", workspace=other_ws, created_by=owner
    )
    state = State.objects.create(
        name="Todo", project=project, workspace=other_ws, group="backlog", default=True
    )
    issue = Issue.objects.create(
        name="Other WS Issue", workspace=other_ws, project=project, state=state, created_by=owner
    )
    return {"workspace": other_ws, "project": project, "issue": issue}


@pytest.fixture
def board_votes_disabled(db, workspace, create_user):
    """A published board with voting DISABLED, for the is_votes_enabled gate."""
    project = Project.objects.create(
        name="No-Vote Project", identifier="NVP", workspace=workspace, created_by=create_user
    )
    ProjectMember.objects.create(
        project=project, member=create_user, workspace=workspace, role=20, is_active=True
    )
    state = State.objects.create(
        name="Todo", project=project, workspace=workspace, group="backlog", default=True
    )
    issue = Issue.objects.create(
        name="No-Vote Issue", workspace=workspace, project=project, state=state, created_by=create_user
    )
    deploy_board = DeployBoard.objects.create(
        entity_name="project",
        entity_identifier=project.id,
        project=project,
        workspace=workspace,
        is_comments_enabled=True,
        is_reactions_enabled=True,
        is_votes_enabled=False,
        intake=None,
    )
    return {"project": project, "issue": issue, "anchor": deploy_board.anchor}


@pytest.fixture
def attacker_client(db, workspace):
    """An authenticated user who is NOT a member of the victim project."""
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"attacker-{uid}@plane.so", username=f"attacker_{uid}")
    user.set_password("test-password")
    user.save()
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def internal_comment(db, workspace, board, create_user):
    """An INTERNAL (non-public) comment on the board's own issue, with its own
    reaction - never shown on the public board, so it must not be readable or
    mutable through the public reaction endpoints either."""
    comment = IssueComment.objects.create(
        issue=board["issue"],
        project=board["project"],
        workspace=workspace,
        comment_html="<p>internal only</p>",
        access="INTERNAL",
        created_by=create_user,
        actor=create_user,
    )
    reaction = CommentReaction.objects.create(
        project=board["project"],
        workspace=workspace,
        comment=comment,
        actor=create_user,
        reaction="fire",
    )
    return {"comment": comment, "reaction": reaction}


@pytest.fixture
def board_issue_reaction(db, workspace, board, create_user):
    """A reaction already on the board's own issue, for destroy() coverage."""
    return IssueReaction.objects.create(
        project=board["project"],
        workspace=workspace,
        issue=board["issue"],
        actor=create_user,
        reaction="smile",
    )


@pytest.fixture
def victim_issue_reaction(db, victim, create_user):
    """A reaction the same user owns, but on an issue in a DIFFERENT project
    (not published by ``board``) - exercises the project binding on destroy()."""
    return IssueReaction.objects.create(
        project=victim["project"],
        workspace=victim["project"].workspace,
        issue=victim["issue"],
        actor=create_user,
        reaction="smile",
    )


# --------------------------------------------------------------------------- #
# Cross-tenant WRITE — must be rejected (404 for issue/comment binding,
# 400 for the intake binding mismatch, per each endpoint's contract below)
# --------------------------------------------------------------------------- #
@pytest.mark.contract
class TestSpacesBoardObjectScope:
    @pytest.mark.django_db
    def test_cannot_comment_on_issue_outside_board_project(self, attacker_client, board, victim):
        response = attacker_client.post(
            comments_url(board["anchor"], victim["issue"].id),
            {"comment_html": "<p>injected</p>"},
            format="json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        assert not IssueComment.objects.filter(
            issue_id=victim["issue"].id, comment_html="<p>injected</p>"
        ).exists()

    @pytest.mark.django_db
    def test_cannot_react_to_issue_outside_board_project(self, attacker_client, board, victim):
        response = attacker_client.post(
            issue_reactions_url(board["anchor"], victim["issue"].id),
            {"reaction": "128512"},
            format="json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )

    @pytest.mark.django_db
    def test_cannot_vote_on_issue_outside_board_project(self, attacker_client, board, victim):
        response = attacker_client.post(
            votes_url(board["anchor"], victim["issue"].id),
            {"vote": 1},
            format="json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )

    @pytest.mark.django_db
    def test_cannot_react_to_comment_outside_board_project(self, attacker_client, board, victim):
        response = attacker_client.post(
            comment_reactions_url(board["anchor"], victim["comment"].id),
            {"reaction": "128512"},
            format="json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )

    @pytest.mark.django_db
    def test_cannot_create_intake_issue_with_foreign_intake(self, attacker_client, board, victim):
        response = attacker_client.post(
            intake_issues_url(board["anchor"], victim["intake"].id),
            {"issue": {"name": "injected intake"}},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )

    @pytest.mark.django_db
    def test_cannot_comment_on_issue_in_other_workspace(self, attacker_client, board, victim_other_ws):
        """The guard binds on workspace_id too — a board's anchor cannot reach an
        issue in a different workspace (true cross-tenant vector)."""
        response = attacker_client.post(
            comments_url(board["anchor"], victim_other_ws["issue"].id),
            {"comment_html": "<p>injected cross-ws</p>"},
            format="json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        assert not IssueComment.objects.filter(
            issue_id=victim_other_ws["issue"].id, comment_html="<p>injected cross-ws</p>"
        ).exists()

    # ----------------------------------------------------------------------- #
    # Feature gate — vote create must honor is_votes_enabled (parity fix)
    # ----------------------------------------------------------------------- #
    @pytest.mark.django_db
    def test_cannot_vote_when_votes_disabled(self, session_client, board_votes_disabled):
        response = session_client.post(
            votes_url(board_votes_disabled["anchor"], board_votes_disabled["issue"].id),
            {"vote": 1},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )

    # ----------------------------------------------------------------------- #
    # Cross-project READ leak — comment list must not surface other projects
    # ----------------------------------------------------------------------- #
    @pytest.mark.django_db
    def test_comment_list_does_not_leak_cross_project(self, attacker_client, board, victim):
        response = attacker_client.get(comments_url(board["anchor"], victim["issue"].id))
        assert response.status_code == status.HTTP_200_OK, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        results = response.data["results"] if isinstance(response.data, dict) else response.data
        returned_ids = {str(c["id"]) for c in results}
        assert str(victim["comment"].id) not in returned_ids, (
            "Victim project's EXTERNAL comment leaked through another board's anchor"
        )

    @pytest.mark.django_db
    def test_comment_list_returns_own_project_comments(self, session_client, board):
        """Positive control: the board's own EXTERNAL comments are still listed
        (guards against an over-broad project_id filter returning nothing)."""
        response = session_client.get(comments_url(board["anchor"], board["issue"].id))
        assert response.status_code == status.HTTP_200_OK, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        results = response.data["results"] if isinstance(response.data, dict) else response.data
        returned_ids = {str(c["id"]) for c in results}
        assert str(board["comment"].id) in returned_ids, (
            "Board's own EXTERNAL comment was wrongly filtered out"
        )

    # ----------------------------------------------------------------------- #
    # Positive controls — legitimate writes on the board's own issue still work
    # ----------------------------------------------------------------------- #
    @pytest.mark.django_db
    def test_can_comment_on_issue_in_board_project(self, session_client, board):
        response = session_client.post(
            comments_url(board["anchor"], board["issue"].id),
            {"comment_html": "<p>legit</p>"},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )

    @pytest.mark.django_db
    def test_vote_list_resolves_board_by_anchor(self, session_client, board, workspace, create_user):
        IssueVote.objects.create(
            issue=board["issue"], actor=create_user, vote=1, project=board["project"], workspace=workspace
        )

        response = session_client.get(votes_url(board["anchor"], board["issue"].id))
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 1
        # Same shape as the issue detail's vote_items, which the Spaces store replaces with this list.
        assert str(response.data[0]["actor_details"]["id"]) == str(create_user.id)

        # The workspace slug is not an anchor.
        response = session_client.get(votes_url(workspace.slug, board["issue"].id))
        assert response.status_code == status.HTTP_200_OK
        assert response.data == []

    @pytest.mark.django_db
    def test_vote_list_hides_issues_the_board_does_not_show(self, session_client, board, workspace, create_user):
        IssueVote.objects.create(
            issue=board["issue"], actor=create_user, vote=1, project=board["project"], workspace=workspace
        )
        Issue.objects.filter(pk=board["issue"].pk).update(archived_at=timezone.now())

        response = session_client.get(votes_url(board["anchor"], board["issue"].id))
        assert response.status_code == status.HTTP_200_OK
        assert response.data == []

    @pytest.mark.django_db
    def test_members_need_a_project_board(self, session_client, board, workspace):
        page_board = DeployBoard.objects.create(
            entity_name="page", entity_identifier=uuid4(), project=board["project"], workspace=workspace
        )

        assert session_client.get(f"/api/public/anchor/{board['anchor']}/members/").status_code == status.HTTP_200_OK
        response = session_client.get(f"/api/public/anchor/{page_board.anchor}/members/")
        assert response.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.django_db
    def test_can_vote_on_issue_in_board_project(self, session_client, board):
        response = session_client.post(
            votes_url(board["anchor"], board["issue"].id),
            {"vote": 1},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )

    @pytest.mark.django_db
    def test_can_react_to_issue_in_board_project(self, session_client, board):
        response = session_client.post(
            issue_reactions_url(board["anchor"], board["issue"].id),
            {"reaction": "128512"},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )

    @pytest.mark.django_db
    def test_can_react_to_comment_in_board_project(self, session_client, board):
        response = session_client.post(
            comment_reactions_url(board["anchor"], board["comment"].id),
            {"reaction": "128512"},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )

    @pytest.mark.django_db
    def test_can_create_intake_issue_with_own_intake(self, session_client, board):
        response = session_client.post(
            intake_issues_url(board["anchor"], board["intake"].id),
            {"issue": {"name": "legit intake issue"}},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )


# --------------------------------------------------------------------------- #
# Read/update/delete scope gaps — the board-scope guards were only applied to
# create(). A caller could still read reactions on an INTERNAL (non-public)
# comment, or reach a comment/reaction they authored through a board it does
# not belong to, via list/update/delete. These mirror the create() coverage
# above for the list/partial_update/destroy paths.
# --------------------------------------------------------------------------- #
@pytest.mark.contract
class TestSpacesBoardObjectScopeMutations:
    # ----------------------------------------------------------------------- #
    # CommentReactionPublicViewSet — INTERNAL comments must stay invisible
    # ----------------------------------------------------------------------- #
    @pytest.mark.django_db
    def test_comment_reaction_list_does_not_leak_internal_comment(self, session_client, board, internal_comment):
        response = session_client.get(comment_reactions_url(board["anchor"], internal_comment["comment"].id))
        assert response.status_code == status.HTTP_200_OK, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        results = response.data["results"] if isinstance(response.data, dict) else response.data
        returned_ids = {str(r["id"]) for r in results}
        assert str(internal_comment["reaction"].id) not in returned_ids, (
            "Reaction on an INTERNAL comment leaked through the public reaction list"
        )

    @pytest.mark.django_db
    def test_cannot_delete_reaction_on_internal_comment(self, session_client, board, internal_comment):
        response = session_client.delete(
            comment_reaction_detail_url(board["anchor"], internal_comment["comment"].id, "fire")
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        assert CommentReaction.objects.filter(id=internal_comment["reaction"].id).exists(), (
            "Reaction on an INTERNAL comment was deleted through the public board"
        )

    @pytest.mark.django_db
    def test_can_delete_own_reaction_on_external_comment(self, session_client, board, create_user):
        reaction = CommentReaction.objects.create(
            project=board["project"],
            workspace=board["project"].workspace,
            comment=board["comment"],
            actor=create_user,
            reaction="tada",
        )
        response = session_client.delete(comment_reaction_detail_url(board["anchor"], board["comment"].id, "tada"))
        assert response.status_code == status.HTTP_204_NO_CONTENT, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        assert not CommentReaction.objects.filter(id=reaction.id).exists()

    # ----------------------------------------------------------------------- #
    # IssueCommentPublicViewSet.partial_update / destroy — must bind pk to
    # this board's project + workspace + issue_id, not just the actor
    # ----------------------------------------------------------------------- #
    @pytest.mark.django_db
    def test_cannot_update_comment_reached_through_wrong_board(self, session_client, board, victim):
        response = session_client.patch(
            comment_detail_url(board["anchor"], board["issue"].id, victim["comment"].id),
            {"comment_html": "<p>hijacked</p>"},
            format="json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        victim["comment"].refresh_from_db()
        assert victim["comment"].comment_html != "<p>hijacked</p>"

    @pytest.mark.django_db
    def test_cannot_delete_comment_reached_through_wrong_board(self, session_client, board, victim):
        response = session_client.delete(comment_detail_url(board["anchor"], board["issue"].id, victim["comment"].id))
        assert response.status_code == status.HTTP_404_NOT_FOUND, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        assert IssueComment.objects.filter(id=victim["comment"].id).exists()

    @pytest.mark.django_db
    def test_can_update_own_comment_in_board_project(self, session_client, board):
        response = session_client.patch(
            comment_detail_url(board["anchor"], board["issue"].id, board["comment"].id),
            {"comment_html": "<p>edited</p>"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )

    @pytest.mark.django_db
    def test_can_delete_own_comment_in_board_project(self, session_client, board):
        response = session_client.delete(comment_detail_url(board["anchor"], board["issue"].id, board["comment"].id))
        assert response.status_code == status.HTTP_204_NO_CONTENT, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        assert not IssueComment.objects.filter(id=board["comment"].id).exists()

    # ----------------------------------------------------------------------- #
    # IssueReactionPublicViewSet.destroy — must bind to project, not just
    # workspace
    # ----------------------------------------------------------------------- #
    @pytest.mark.django_db
    def test_cannot_delete_reaction_on_issue_outside_board_project(
        self, session_client, board, victim, victim_issue_reaction
    ):
        response = session_client.delete(issue_reaction_detail_url(board["anchor"], victim["issue"].id, "smile"))
        assert response.status_code == status.HTTP_404_NOT_FOUND, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        assert IssueReaction.objects.filter(id=victim_issue_reaction.id).exists(), (
            "Reaction on an issue outside the board's project was deleted through this board"
        )

    @pytest.mark.django_db
    def test_can_delete_own_reaction_on_issue_in_board_project(self, session_client, board, board_issue_reaction):
        response = session_client.delete(issue_reaction_detail_url(board["anchor"], board["issue"].id, "smile"))
        assert response.status_code == status.HTTP_204_NO_CONTENT, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        assert not IssueReaction.objects.filter(id=board_issue_reaction.id).exists()


# --------------------------------------------------------------------------- #
# IssueCommentPublicViewSet — only the author may edit, and only the comment
# content is writable; actor, access, issue and parent stay server-controlled
# --------------------------------------------------------------------------- #
@pytest.mark.contract
class TestSpacesBoardCommentWritableFields:
    @pytest.fixture
    def other_user(self, db):
        uid = uuid4().hex[:8]
        return User.objects.create(email=f"other-{uid}@plane.so", username=f"other_{uid}")

    @pytest.mark.django_db
    def test_update_only_changes_comment_content(self, session_client, board, victim, other_user, create_user):
        comment = board["comment"]
        response = session_client.patch(
            comment_detail_url(board["anchor"], board["issue"].id, comment.id),
            {
                "comment_html": "<p>edited</p>",
                "actor": str(other_user.id),
                "access": "INTERNAL",
                "issue": str(victim["issue"].id),
                "parent": str(victim["comment"].id),
            },
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        comment.refresh_from_db()
        assert comment.comment_html == "<p>edited</p>"
        assert comment.actor_id == create_user.id
        assert comment.access == "EXTERNAL"
        assert comment.issue_id == board["issue"].id
        assert comment.parent_id is None

    @pytest.mark.django_db
    def test_non_author_cannot_update_comment(self, attacker_client, board):
        comment = board["comment"]
        response = attacker_client.patch(
            comment_detail_url(board["anchor"], board["issue"].id, comment.id),
            {"comment_html": "<p>not mine</p>"},
            format="json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        comment.refresh_from_db()
        assert comment.comment_html == "<p>board external comment</p>"

    @pytest.mark.django_db
    def test_update_activity_has_previous_content(self, session_client, board):
        comment = board["comment"]
        with mock.patch("plane.space.views.issue.issue_activity") as activity:
            response = session_client.patch(
                comment_detail_url(board["anchor"], board["issue"].id, comment.id),
                {"comment_html": "<p>edited</p>"},
                format="json",
            )
        assert response.status_code == status.HTTP_200_OK, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        current_instance = json.loads(activity.delay.call_args.kwargs["current_instance"])
        assert current_instance["comment_html"] == "<p>board external comment</p>"

    @pytest.mark.django_db
    def test_create_ignores_system_fields(self, session_client, board, victim, other_user, create_user):
        response = session_client.post(
            comments_url(board["anchor"], board["issue"].id),
            {
                "comment_html": "<p>new</p>",
                "actor": str(other_user.id),
                "access": "INTERNAL",
                "parent": str(victim["comment"].id),
            },
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        comment = IssueComment.objects.get(id=response.data["id"])
        assert comment.actor_id == create_user.id
        assert comment.access == "EXTERNAL"
        assert comment.parent_id is None


@pytest.mark.contract
class TestSpacesBoardHiddenReads:
    """Intake submissions are readable only by their author, and comments only on work items the board shows."""

    @pytest.fixture
    def intake_issue(self, db, workspace, board, create_user):
        issue = Issue.objects.create(
            name="Private intake submission", workspace=workspace, project=board["project"], created_by=create_user
        )
        intake_issue = IntakeIssue.objects.create(
            intake=board["intake"], issue=issue, project=board["project"], workspace=workspace, status=-2
        )
        # save() resets created_by outside a request, so set the author directly.
        IntakeIssue.objects.filter(pk=intake_issue.pk).update(created_by=create_user)
        return intake_issue

    @pytest.mark.django_db
    def test_intake_list_hides_other_users_submissions(self, attacker_client, board, intake_issue):
        response = attacker_client.get(intake_issues_url(board["anchor"], board["intake"].id))
        assert response.status_code == status.HTTP_200_OK
        assert response.data == []

    @pytest.mark.django_db
    def test_intake_list_shows_own_submissions(self, session_client, board, intake_issue):
        response = session_client.get(intake_issues_url(board["anchor"], board["intake"].id))
        assert response.status_code == status.HTTP_200_OK
        assert [str(row["id"]) for row in response.data] == [str(intake_issue.issue_id)]

    @pytest.mark.django_db
    def test_intake_list_rejects_an_intake_the_board_does_not_publish(self, session_client, board, workspace):
        other_intake = Intake.objects.create(name="Second Intake", project=board["project"], workspace=workspace)
        response = session_client.get(intake_issues_url(board["anchor"], other_intake.id))
        assert response.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.django_db
    def test_intake_retrieve_hides_other_users_submissions(self, attacker_client, board, intake_issue):
        response = attacker_client.get(f"{intake_issues_url(board['anchor'], board['intake'].id)}{intake_issue.id}/")
        assert response.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.django_db
    def test_comments_hidden_on_issue_the_board_does_not_show(self, board):
        Issue.objects.filter(pk=board["issue"].pk).update(archived_at=timezone.now())
        response = APIClient().get(comments_url(board["anchor"], board["issue"].id))
        assert response.status_code == status.HTTP_200_OK
        assert response.data == []

    @pytest.mark.django_db
    def test_comment_reactions_hidden_on_issue_the_board_does_not_show(self, session_client, board, create_user):
        CommentReaction.objects.create(
            comment=board["comment"],
            project=board["project"],
            workspace=board["project"].workspace,
            actor=create_user,
            reaction="+1",
        )
        url = comment_reactions_url(board["anchor"], board["comment"].id)
        assert len(session_client.get(url).data) == 1
        Issue.objects.filter(pk=board["issue"].pk).update(archived_at=timezone.now())
        assert session_client.get(url).data == []


@pytest.mark.contract
@pytest.mark.django_db
class TestSpacesBoardHiddenWrites:
    """Comments, reactions and votes are writable only on work items the board shows, as they are readable."""

    @pytest.fixture(params=["archived", "draft", "triage"])
    def hidden_board(self, request, board):
        issue = Issue.objects.filter(pk=board["issue"].pk)
        if request.param == "archived":
            issue.update(archived_at=timezone.now())
        elif request.param == "draft":
            issue.update(is_draft=True)
        else:
            State.objects.filter(pk=board["issue"].state_id).update(group="triage")
        return board

    def test_cannot_react_to_comment(self, attacker_client, hidden_board):
        response = attacker_client.post(
            comment_reactions_url(hidden_board["anchor"], hidden_board["comment"].id),
            {"reaction": "128512"},
            format="json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert not CommentReaction.objects.filter(comment=hidden_board["comment"]).exists()
        assert not ProjectPublicMember.objects.filter(project=hidden_board["project"]).exists()

    def test_cannot_change_own_comment_reactions_and_vote(self, session_client, hidden_board, create_user):
        anchor, issue, comment = (hidden_board[key] for key in ("anchor", "issue", "comment"))
        scope = {"project": hidden_board["project"], "workspace": issue.workspace, "actor": create_user}
        CommentReaction.objects.create(comment=comment, reaction="tada", **scope)
        IssueReaction.objects.create(issue=issue, reaction="smile", **scope)
        IssueVote.objects.create(issue=issue, vote=1, **scope)
        comment_url = comment_detail_url(anchor, issue.id, comment.id)

        answers = {
            "edit comment": session_client.patch(comment_url, {"comment_html": "<p>edited</p>"}, format="json"),
            "delete comment reaction": session_client.delete(comment_reaction_detail_url(anchor, comment.id, "tada")),
            "delete reaction": session_client.delete(issue_reaction_detail_url(anchor, issue.id, "smile")),
            "delete vote": session_client.delete(votes_url(anchor, issue.id)),
            "delete comment": session_client.delete(comment_url),
        }

        assert {name: answer.status_code for name, answer in answers.items()} == dict.fromkeys(answers, 404)
        assert IssueComment.objects.get(pk=comment.pk).comment_html == comment.comment_html
        assert CommentReaction.objects.filter(comment=comment).exists()
        assert IssueReaction.objects.filter(issue=issue).exists()
        assert IssueVote.objects.filter(issue=issue).exists()

    def test_can_delete_own_vote_on_issue_the_board_shows(self, session_client, board, create_user):
        issue = board["issue"]
        IssueVote.objects.create(
            issue=issue, project=board["project"], workspace=issue.workspace, actor=create_user, vote=1
        )
        response = session_client.delete(votes_url(board["anchor"], issue.id))
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not IssueVote.objects.filter(issue=issue).exists()
