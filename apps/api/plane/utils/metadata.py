# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import logging

# Third party imports
from rest_framework.metadata import SimpleMetadata

logger = logging.getLogger("plane.api")


class SafeSimpleMetadata(SimpleMetadata):
    """OPTIONS metadata that tolerates views without a ``serializer_class``.

    DRF describes the input fields of each POST and PUT a view allows by asking the view for its serializer.
    Views that build their serializer inside the handler set no ``serializer_class``, so that call raises and
    the OPTIONS request fails with a 500. Such views answer with the basic metadata and no ``actions``.
    """

    def determine_actions(self, request, view):
        try:
            view.get_serializer_class()
        except AssertionError:
            return {}
        try:
            return super().determine_actions(request, view)
        except Exception as e:
            # OPTIONS only describes the endpoint, so a failure here must not become a 500
            logger.warning("Skipped OPTIONS actions metadata for %s: %s", view.__class__.__name__, e)
            return {}
