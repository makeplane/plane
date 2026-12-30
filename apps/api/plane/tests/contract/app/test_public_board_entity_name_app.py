# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Imported pytest fixtures are requested by parameter name, which F811 misreads as redefinition.
# ruff: noqa: F811

"""Each public board read answers only for the link of a published project.

Only projects can be published, so a board of another kind is created directly here. Its link
gets the answer the read gives a link that does not exist.
"""

from uuid import uuid4

import pytest

from plane.db.models import CommentReaction, Cycle, DeployBoard, IntakeIssue, IssueVote, Label, Module
from plane.tests.contract.app.test_space_asset_binding_app import DESC, _asset, _no_storage  # noqa: F401
from plane.tests.contract.app.test_spaces_board_object_scope_app import board  # noqa: F401

NOT_PUBLISHED = (404, {"error": "Project is not published"})
INVALID_ANCHOR = (404, {"error": "Invalid anchor"})
NO_OBJECT = (404, {"error": "The required object does not exist."})
NO_COMMENT = (404, {"detail": "No IssueComment matches the given query."})
NO_ASSET = (404, {"error": "Requested resource could not be found."})
EMPTY_LIST = (200, [])

# Every GET under /api/public/ that takes a board link: its answer for a link that does not exist,
# and the seeded row its answer for a project link names (the asset read redirects to storage instead).
# The work item reaction list is left out: it answers an empty list for every link.
READS = {
    "anchor/{anchor}/settings/": (NO_OBJECT, "project"),
    "anchor/{anchor}/meta/": (NOT_PUBLISHED, "project"),
    "anchor/{anchor}/issues/": (NOT_PUBLISHED, "issue"),
    "anchor/{anchor}/cycles/": (INVALID_ANCHOR, "cycle"),
    "anchor/{anchor}/modules/": (INVALID_ANCHOR, "module"),
    "anchor/{anchor}/states/": (INVALID_ANCHOR, "state"),
    "anchor/{anchor}/labels/": (INVALID_ANCHOR, "label"),
    "anchor/{anchor}/members/": (INVALID_ANCHOR, "member"),
    "anchor/{anchor}/issues/{issue}/": (NO_OBJECT, "issue"),
    "anchor/{anchor}/issues/{issue}/comments/": (EMPTY_LIST, "comment"),
    "anchor/{anchor}/issues/{issue}/comments/{comment}/": (NO_COMMENT, "comment"),
    "anchor/{anchor}/issues/{issue}/votes/": (EMPTY_LIST, "member"),
    "anchor/{anchor}/comments/{comment}/reactions/": (EMPTY_LIST, "reaction"),
    "anchor/{anchor}/intakes/{intake}/intake-issues/": (NO_OBJECT, "issue"),
    "anchor/{anchor}/intakes/{intake}/inbox-issues/": (NO_OBJECT, "issue"),
    "anchor/{anchor}/intakes/{intake}/intake-issues/{intake_issue}/": (NO_OBJECT, "issue"),
    "assets/v2/anchor/{anchor}/{asset}/": (NO_ASSET, None),
}


@pytest.fixture
def ids(board, workspace, create_user):
    """The published project board, with a row behind every read."""
    scope = {"project": board["project"], "workspace": workspace}
    reaction = CommentReaction.objects.create(comment=board["comment"], actor=create_user, reaction="+1", **scope)
    IssueVote.objects.create(issue=board["issue"], actor=create_user, vote=1, **scope)
    intake_issue = IntakeIssue.objects.create(intake=board["intake"], issue=board["issue"], **scope)
    # save() resets created_by outside a request, and a submission is only shown to its author.
    IntakeIssue.objects.filter(pk=intake_issue.pk).update(created_by=create_user)
    return {
        "project": board["project"].id,
        "member": create_user.id,
        "state": board["issue"].state_id,
        "cycle": Cycle.objects.create(name="Cycle", owned_by=create_user, **scope).id,
        "module": Module.objects.create(name="Module", **scope).id,
        "label": Label.objects.create(name="Label", **scope).id,
        "issue": board["issue"].id,
        "comment": board["comment"].id,
        "reaction": reaction.id,
        "intake": board["intake"].id,
        "intake_issue": intake_issue.id,
        "asset": _asset(board["project"], DESC, issue=board["issue"]).id,
    }


@pytest.fixture(params=["page", "view", "unknown"])
def other_link(request, board, workspace):
    """A link that is not a published project: a board of another kind on the same project, or no board."""
    if request.param == "unknown":
        return uuid4().hex
    return DeployBoard.objects.create(
        entity_name=request.param,
        entity_identifier=uuid4(),
        project=board["project"],
        workspace=workspace,
        intake=board["intake"],
        is_comments_enabled=True,
        is_reactions_enabled=True,
        is_votes_enabled=True,
    ).anchor


def _get(client, path, anchor, ids):
    return client.get("/api/public/" + path.format(anchor=anchor, **ids))


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("path", READS)
class TestPublicBoardEntityName:
    """The requests are signed in: some of these reads need a session, and signed-out requests share a rate limit."""

    def test_project_link_is_served(self, session_client, board, ids, path):
        response = _get(session_client, path, board["anchor"], ids)

        seeded = READS[path][1]
        if seeded is None:
            assert response.status_code == 302
        else:
            assert response.status_code == 200
            assert str(ids[seeded]) in response.content.decode()

    def test_other_link_is_not_found(self, session_client, other_link, ids, path):
        response = _get(session_client, path, other_link, ids)

        assert (response.status_code, response.data) == READS[path][0]
