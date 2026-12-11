# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from django.test import RequestFactory, override_settings

from plane.utils.ip_address import get_client_ip


def _req(xff=None, remote="10.0.0.1"):
    extra = {"REMOTE_ADDR": remote}
    if xff is not None:
        extra["HTTP_X_FORWARDED_FOR"] = xff
    return RequestFactory().get("/", **extra)


@pytest.mark.unit
class TestGetClientIp:
    @override_settings(REST_FRAMEWORK={"NUM_PROXIES": 1})
    def test_spoofed_leftmost_entry_ignored(self):
        assert get_client_ip(_req("203.0.113.7, 198.51.100.2")) == "198.51.100.2"

    @override_settings(REST_FRAMEWORK={"NUM_PROXIES": 2})
    def test_two_proxies(self):
        assert get_client_ip(_req("203.0.113.7, 198.51.100.2, 192.0.2.9")) == "198.51.100.2"

    @override_settings(REST_FRAMEWORK={"NUM_PROXIES": 1})
    def test_garbage_falls_back_to_remote_addr(self):
        assert get_client_ip(_req("x")) == "10.0.0.1"

    @override_settings(REST_FRAMEWORK={"NUM_PROXIES": 0})
    def test_no_proxies_uses_remote_addr(self):
        assert get_client_ip(_req("203.0.113.7")) == "10.0.0.1"

    @override_settings(REST_FRAMEWORK={"NUM_PROXIES": 1})
    def test_no_header(self):
        assert get_client_ip(_req()) == "10.0.0.1"
