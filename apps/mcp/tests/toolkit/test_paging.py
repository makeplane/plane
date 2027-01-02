# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Pagination envelope helpers."""

from __future__ import annotations

import pytest

from plane_mcp.toolkit.paging import (
    ENVELOPE_FIELDS,
    WORKITEM_EXPAND,
    dump_results,
    envelope,
    expand_error,
    workitem_page,
)

PAGE_DICT = {
    "results": [{"id": "a"}],
    "total_count": 9,
    "count": 1,
    "next_cursor": "NEXT",
    "prev_cursor": "PREV",
    "next_page_results": True,
    "prev_page_results": False,
}


ITEM = {"id": "a", "name": "n"}


def test_sparse_fieldset_selects_only_requested_fields():
    assert dump_results([ITEM], "id") == [{"id": "a"}]


def test_whitespace_and_empty_entries_in_fields_are_tolerated():
    assert dump_results([ITEM], " id , ,name ") == [ITEM]


def test_no_fields_keeps_everything():
    assert dump_results([ITEM], None) == [ITEM]


def test_none_and_empty_pages_are_empty_lists():
    assert dump_results(None, "id") == []
    assert dump_results([], None) == []


def test_a_field_the_record_does_not_have_is_simply_absent():
    assert dump_results([ITEM], "id,priority") == [{"id": "a"}]


def test_a_page_of_bare_ids_passes_through_whatever_fields_says():
    assert dump_results(["a", "b"], "id") == ["a", "b"]


def test_a_complete_page_keeps_every_envelope_field():
    enveloped = envelope(PAGE_DICT)

    assert enveloped == PAGE_DICT
    assert all(field in enveloped for field in ENVELOPE_FIELDS)


def test_an_envelope_honours_fields_on_its_results():
    page = {**PAGE_DICT, "results": [ITEM]}

    assert envelope(page, "name")["results"] == [{"name": "n"}]


def test_an_unpaginated_response_is_refused_rather_than_defaulted():
    """Several Plane list routes answer `results` with no cursor fields.

    Defaulting them to None would hand back `next_cursor: null`, which reads as
    "that was the last page" -- a truncated answer presented as a complete one.
    The error names the fields and what to do instead.
    """
    with pytest.raises(TypeError) as caught:
        envelope({"results": [{"id": "a"}]})

    message = str(caught.value)
    assert "next_cursor" in message
    assert "does not paginate" in message


@pytest.mark.parametrize("answer", [[{"id": "a"}], None, "ok"], ids=["bare-list", "nothing", "text"])
def test_an_answer_that_is_not_a_page_at_all_is_refused(answer):
    with pytest.raises(TypeError, match="does not paginate"):
        envelope(answer)


@pytest.mark.parametrize("missing", ENVELOPE_FIELDS)
def test_a_dict_missing_any_single_field_is_refused(missing):
    page = {k: v for k, v in PAGE_DICT.items() if k != missing}

    with pytest.raises(TypeError, match=missing):
        envelope(page)


def test_a_null_cursor_is_kept_when_the_field_is_present():
    """Present-but-null means the last page; only absent is ambiguous."""
    enveloped = envelope({**PAGE_DICT, "next_cursor": None, "next_page_results": False})

    assert enveloped["next_cursor"] is None


# --- expand ---------------------------------------------------------------------


@pytest.mark.parametrize("expand", ["", "assignees", "assignees,labels", " labels , state ", "project,", ",,"])
def test_a_permitted_expand_is_accepted(expand):
    assert expand_error(expand) is None


def test_every_advertised_expand_is_accepted():
    assert expand_error(",".join(WORKITEM_EXPAND)) is None


def test_a_stray_expand_is_named_with_what_is_allowed():
    message = expand_error("assignees,created_by,parent")

    assert message is not None
    assert message.startswith("Error: expand does not take: created_by, parent.")
    for allowed in WORKITEM_EXPAND:
        assert allowed in message


# --- workitem_page ----------------------------------------------------------------

ENDPOINT = "workspaces/ws/projects/p/cycles/c/cycle-issues"


class Client:
    """Records the one GET `workitem_page` makes and answers with a page."""

    def __init__(self, answer=None) -> None:
        self.answer = PAGE_DICT if answer is None else answer
        self.gets: list[tuple[str, dict | None]] = []

    def get(self, endpoint, params=None):
        self.gets.append((endpoint, params))
        return self.answer


def test_a_bad_expand_is_refused_without_a_request():
    client = Client()

    result = workitem_page(client, ENDPOINT, expand="created_by")

    assert isinstance(result, str) and result.startswith("Error: expand does not take: created_by")
    assert not client.gets


def test_a_page_larger_than_the_limit_is_refused_without_a_request():
    client = Client()

    result = workitem_page(client, ENDPOINT, per_page=101)

    assert isinstance(result, str) and result.startswith("Error: per_page is between 1 and 100")
    assert not client.gets


def test_the_request_goes_to_the_endpoint_with_the_query_it_was_given():
    client = Client()

    result = workitem_page(
        client,
        ENDPOINT,
        order_by="-created_at",
        cursor="10:1:0",
        per_page=25,
        expand="assignees,labels",
        fields="id",
    )

    assert client.gets == [
        (
            ENDPOINT,
            {
                "order_by": "-created_at",
                "per_page": 25,
                "cursor": "10:1:0",
                "expand": "assignees,labels",
                "fields": "id",
            },
        )
    ]
    assert set(result) == {"results", *ENVELOPE_FIELDS}
    assert result["next_cursor"] == "NEXT"


def test_a_page_asked_for_without_a_size_is_bounded():
    """Plane's own default is 1000 whole work items, ten times the largest size a caller may name."""
    client = Client()

    workitem_page(client, ENDPOINT)

    assert client.gets == [(ENDPOINT, {"per_page": 100})]


def test_a_cursor_sent_alone_brings_the_page_size_it_was_issued_for():
    """Plane multiplies the cursor's page number by this request's per_page, and by 1000 when there is none."""
    client = Client()

    workitem_page(client, ENDPOINT, cursor="50:1:0")

    assert client.gets == [(ENDPOINT, {"per_page": 50, "cursor": "50:1:0"})]


def test_a_page_size_the_caller_names_is_the_one_sent():
    client = Client()

    workitem_page(client, ENDPOINT, cursor="50:1:0", per_page=25)

    assert client.gets == [(ENDPOINT, {"per_page": 25, "cursor": "50:1:0"})]


def test_a_cursor_cannot_carry_a_page_larger_than_the_limit():
    client = Client()

    result = workitem_page(client, ENDPOINT, cursor="1000:1:0")

    assert result.startswith("Error: per_page is between 1 and 100")
    assert client.gets == []


def test_expand_and_fields_are_sent_without_the_spaces_around_their_commas():
    """Plane splits on "," and matches each piece exactly: " labels" expands nothing, " name" selects nothing."""
    client = Client({**PAGE_DICT, "results": [ITEM]})

    workitem_page(client, ENDPOINT, expand="assignees, labels", fields=" id , name ")

    assert client.gets[0][1] == {"per_page": 100, "expand": "assignees,labels", "fields": "id,name"}


def test_fields_trim_the_results_of_the_page():
    client = Client({**PAGE_DICT, "results": [ITEM]})

    result = workitem_page(client, ENDPOINT, fields="name")

    assert result["results"] == [{"name": "n"}]


def test_a_response_that_does_not_paginate_is_not_passed_off_as_a_page():
    client = Client({"results": [{"id": "a"}]})

    with pytest.raises(TypeError, match="does not paginate"):
        workitem_page(client, ENDPOINT)
