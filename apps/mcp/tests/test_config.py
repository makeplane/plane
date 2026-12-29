# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Which Plane instance the server talks to, and that it never guesses."""

from __future__ import annotations

import pytest

from plane_mcp.config import ConfigurationError, plane_base_url


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.delenv("PLANE_BASE_URL", raising=False)
    monkeypatch.delenv("PLANE_INTERNAL_BASE_URL", raising=False)


def test_the_public_url_is_used_when_it_is_the_only_one(monkeypatch):
    monkeypatch.setenv("PLANE_BASE_URL", "https://plane.example.com")

    assert plane_base_url() == "https://plane.example.com"


def test_the_internal_url_wins_over_the_public_one(monkeypatch):
    monkeypatch.setenv("PLANE_BASE_URL", "https://plane.example.com")
    monkeypatch.setenv("PLANE_INTERNAL_BASE_URL", "http://api:8000")

    assert plane_base_url() == "http://api:8000"


def test_the_internal_url_alone_is_enough(monkeypatch):
    monkeypatch.setenv("PLANE_INTERNAL_BASE_URL", "http://api:8000")

    assert plane_base_url() == "http://api:8000"


def test_an_empty_internal_url_falls_back_to_the_public_one(monkeypatch):
    monkeypatch.setenv("PLANE_BASE_URL", "https://plane.example.com")
    monkeypatch.setenv("PLANE_INTERNAL_BASE_URL", "")

    assert plane_base_url() == "https://plane.example.com"


def test_a_blank_internal_url_falls_back_to_the_public_one(monkeypatch):
    monkeypatch.setenv("PLANE_BASE_URL", "https://plane.example.com")
    monkeypatch.setenv("PLANE_INTERNAL_BASE_URL", "   ")

    assert plane_base_url() == "https://plane.example.com"


@pytest.mark.parametrize("raw", ["https://plane.example.com/", "https://plane.example.com///"])
def test_trailing_slashes_are_stripped(monkeypatch, raw):
    monkeypatch.setenv("PLANE_BASE_URL", raw)

    assert plane_base_url() == "https://plane.example.com"


def test_a_path_prefix_is_kept(monkeypatch):
    monkeypatch.setenv("PLANE_BASE_URL", "https://example.com/plane/")

    assert plane_base_url() == "https://example.com/plane"


def test_surrounding_whitespace_is_stripped(monkeypatch):
    monkeypatch.setenv("PLANE_BASE_URL", "  https://plane.example.com/ \n")

    assert plane_base_url() == "https://plane.example.com"


def test_neither_variable_set_is_a_configuration_error():
    with pytest.raises(ConfigurationError) as caught:
        plane_base_url()

    assert "PLANE_BASE_URL" in str(caught.value)


@pytest.mark.parametrize("blank", ["", "   ", "/"])
def test_a_blank_value_counts_as_unset(monkeypatch, blank):
    monkeypatch.setenv("PLANE_BASE_URL", blank)

    with pytest.raises(ConfigurationError):
        plane_base_url()


def test_there_is_no_fallback_host(monkeypatch):
    """A default pointing at a hosted instance would send a self-hoster's API key
    to a server that is not theirs the first time the variable is misspelt."""
    monkeypatch.setenv("PLANE_BASEURL", "https://plane.example.com")  # a typo

    with pytest.raises(ConfigurationError):
        plane_base_url()


def test_a_configuration_error_is_a_runtime_error():
    assert issubclass(ConfigurationError, RuntimeError)


@pytest.mark.parametrize(
    "raw", ["plane.example.com", "localhost:8000", "ftp://plane.example.com", "https://", "//host"]
)
def test_a_base_url_that_is_not_a_url_is_a_configuration_error(monkeypatch, raw):
    """Otherwise the server starts, and every request fails looking like a rejected key."""
    monkeypatch.setenv("PLANE_BASE_URL", raw)

    with pytest.raises(ConfigurationError, match="PLANE_BASE_URL must be a full URL"):
        plane_base_url()


def test_the_error_names_the_variable_that_was_wrong(monkeypatch):
    monkeypatch.setenv("PLANE_BASE_URL", "https://plane.example.com")
    monkeypatch.setenv("PLANE_INTERNAL_BASE_URL", "api:8000")

    with pytest.raises(ConfigurationError, match="PLANE_INTERNAL_BASE_URL must be a full URL"):
        plane_base_url()
