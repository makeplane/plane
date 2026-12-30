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

from plane.db.models import CommentReaction, DeployBoard, IntakeIssue, IssueVote
from plane.tests.contract.app.test_space_asset_binding_app import DESC, _asset, _no_storage  # noqa: F401
from plane.tests.contract.app.test_spaces_board_object_scope_app import board  # noqa: F401

NOT_PUBLISHED = (404, {"error": "Project is not published"})
INVALID_ANCHOR = (404, {"error": "Invalid anchor"})
NO_OBJECT = (404, {"error": "The required object does not exist."})
EMPTY_LIST = (200, [])

# Every GET under /api/public/ that takes a board link, with its answer for a link that does not exist.
# The work item reaction list is left out: it answers an empty list for every link.
READS = {
    "anchor/{anchor}/settings/": NO_OBJECT,
    "anchor/{anchor}/meta/": NOT_PUBLISHED,
    "anchor/{anchor}/issues/": NOT_PUBLISHED,
    "anchor/{anchor}/cycles/": INVALID_ANCHOR,
    "anchor/{anchor}/modules/": INVALID_ANCHOR,
    "anchor/{anchor}/states/": INVALID_ANCHOR,
    "anchor/{anchor}/labels/": INVALID_ANCHOR,
    "anchor/{anchor}/members/": INVALID_ANCHOR,
    "anchor/{anchor}/issues/{issue}/": NO_OBJECT,
    "anchor/{anchor}/issues/{issue}/comments/": EMPTY_LIST,
    "anchor/{anchor}/issues/{issue}/comments/{comment}/": (404, {"detail": "No IssueComment matches the given query."}),
    "anchor/{anchor}/issues/{issue}/votes/": EMPTY_LIST,
    "anchor/{anchor}/comments/{comment}/reactions/": EMPTY_LIST,
    "anchor/{anchor}/intakes/{intake}/intake-issues/": NO_OBJECT,
    "anchor/{anchor}/intakes/{intake}/inbox-issues/": NO_OBJECT,
    "anchor/{anchor}/intakes/{intake}/intake-issues/{intake_issue}/": NO_OBJECT,
    "assets/v2/anchor/{anchor}/{asset}/": (404, {"error": "Requested resource could not be found."}),
}


@pytest.fixture
def ids(board, workspace, create_user):
    """The published project board, with a row behind each read that would otherwise be empty."""
    scope = {"project": board["project"], "workspace": workspace}
    CommentReaction.objects.create(comment=board["comment"], actor=create_user, reaction="+1", **scope)
    IssueVote.objects.create(issue=board["issue"], actor=create_user, vote=1, **scope)
    intake_issue = IntakeIssue.objects.create(intake=board["intake"], issue=board["issue"], **scope)
    # save() resets created_by outside a request, and a submission is only shown to its author.
    IntakeIssue.objects.filter(pk=intake_issue.pk).update(created_by=create_user)
    return {
        "issue": board["issue"].id,
        "comment": board["comment"].id,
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


def _answer(client, path, anchor, ids):
    response = client.get("/api/public/" + path.format(anchor=anchor, **ids))
    return response.status_code, getattr(response, "data", None)


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("path", READS)
class TestPublicBoardEntityName:
    """The requests are signed in: some of these reads need a session, and signed-out requests share a rate limit."""

    def test_project_link_is_served(self, session_client, board, ids, path):
        status_code, data = _answer(session_client, path, board["anchor"], ids)

        # The asset read redirects to storage.
        assert status_code in (200, 302)
        assert (status_code, data) != READS[path]

    def test_other_link_is_not_found(self, session_client, other_link, ids, path):
        assert _answer(session_client, path, other_link, ids) == READS[path]
