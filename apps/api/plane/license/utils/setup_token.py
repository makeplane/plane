# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The one-time token the instance setup form asks for.

It lives in the database so that every API replica prints and accepts the same one. It is stored as
plain text: the API log shows it anyway, and it is deleted when setup completes.
"""

# Python imports
import secrets

# Module imports
from plane.license.models import InstanceConfiguration

SETUP_TOKEN_KEY = "INSTANCE_SETUP_TOKEN"


def get_or_create_setup_token():
    configuration, _ = InstanceConfiguration.objects.get_or_create(
        key=SETUP_TOKEN_KEY, defaults={"value": secrets.token_hex(16), "category": "SETUP"}
    )
    return configuration.value


def is_valid_setup_token(token):
    expected = InstanceConfiguration.objects.filter(key=SETUP_TOKEN_KEY).values_list("value", flat=True).first()
    return bool(expected) and secrets.compare_digest(token.strip().encode(), expected.encode())


def delete_setup_token():
    """Delete the token and return whether it was still there."""
    # A soft-deleted row would keep the token in the table
    deleted, _ = InstanceConfiguration.objects.filter(key=SETUP_TOKEN_KEY).delete(soft=False)
    return deleted > 0
