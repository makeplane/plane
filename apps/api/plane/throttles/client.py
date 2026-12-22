# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from rest_framework.throttling import AnonRateThrottle

from plane.utils.ip_address import client_network


class ClientNetworkMixin:
    """For throttles that key on the client address: one IPv6 /64 network is one client."""

    def get_ident(self, request):
        return client_network(super().get_ident(request))


class ClientAnonRateThrottle(ClientNetworkMixin, AnonRateThrottle):
    """The default limit for signed-out requests."""
