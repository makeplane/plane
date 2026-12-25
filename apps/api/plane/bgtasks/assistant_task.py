# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from celery import shared_task

# Module imports
from plane.assistant import agent

QUEUE = "assistant"


# its own queue and workers: a turn waits for a model for seconds and must not hold up other tasks
@shared_task(queue=QUEUE, ignore_result=True, acks_late=False, soft_time_limit=420, time_limit=450)
def run_assistant_turn(conversation_id):
    agent.run_turn(conversation_id)
