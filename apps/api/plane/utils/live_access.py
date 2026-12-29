# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import json

# Third party imports
from redis.exceptions import RedisError

# Module imports
from plane.settings.redis import redis_instance
from plane.utils.exception_logger import log_exception

# The live servers' server-to-server channel (apps/live/src/extensions/redis.ts)
LIVE_ADMIN_CHANNEL = "hocuspocus:admin"
# Seconds the request may wait for Redis to connect, and then for each of its answers
PUBLISH_TIMEOUT = 2


def refresh_live_page_access(page_id):
    """Have the live servers ask live-access again for every open connection to the page.

    Call it after the change is saved. The change stands even when the message cannot be sent.
    """
    try:
        redis = redis_instance(socket_connect_timeout=PUBLISH_TIMEOUT, socket_timeout=PUBLISH_TIMEOUT)
        redis.publish(LIVE_ADMIN_CHANNEL, json.dumps({"command": "refresh_access", "docId": str(page_id)}))
    except RedisError as e:
        log_exception(e)
