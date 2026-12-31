# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""model_activity treats update payloads as field diffs, including a deleted key."""

import json
from unittest import mock
from uuid import uuid4

import pytest

from plane.bgtasks.webhook_task import model_activity

pytestmark = [pytest.mark.unit, pytest.mark.django_db]


def test_model_activity_does_not_treat_deleted_true_as_a_hard_delete():
    model_id = str(uuid4())
    with mock.patch("plane.bgtasks.webhook_task.webhook_activity") as webhook_activity:
        model_activity(
            model_name="issue",
            model_id=model_id,
            requested_data={"deleted": True, "name": "Renamed"},
            current_instance=json.dumps({"name": "Original"}),
            actor_id=str(uuid4()),
            slug="test-workspace",
            origin="http://testserver",
        )

    verbs = [call.kwargs.get("verb") for call in webhook_activity.delay.call_args_list]
    assert "deleted" not in verbs
    assert "updated" in verbs
