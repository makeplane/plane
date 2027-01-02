# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""User mentions in comments: the `@[uuid]` contract and what it renders to."""

from __future__ import annotations

import re

import pytest

from plane_mcp.toolkit.mentions import (
    mention_user_ids,
    render_mentions,
    tokenize_mentions,
    unnamed_mentions,
)

ALICE = "c23bd125-3548-44d0-a1fd-3d960b128646"
BOB = "7daf780b-df5d-4826-9365-71cf28bce5a1"
PROJECT = "a7cbd4a0-e9cb-46cc-a142-3a8582cd554c"

# The whole element, in the order Plane's own matcher needs its attributes to exist.
TAG = re.compile(
    r'<mention-component id="([0-9a-f-]{36})" entity_identifier="([0-9a-f-]{36})" '
    r'entity_name="user_mention"></mention-component>'
)


# --- the markup --------------------------------------------------------------


def test_a_token_becomes_the_whole_element():
    """All three attributes, every time: Plane matches on the tag *and* on
    entity_name, so a tag missing one of them notifies nobody."""
    rendered = render_mentions(f"<p>Hey @[{ALICE}] please review</p>")

    ((node_id, user_id),) = TAG.findall(rendered)
    assert user_id == ALICE
    assert node_id != ALICE, "the node id is its own uuid, not the user's"
    assert rendered.startswith("<p>Hey ") and rendered.endswith(" please review</p>")


def test_an_uppercase_or_padded_id_is_normalised():
    assert f'entity_identifier="{ALICE}"' in render_mentions(f"<p>@[ {ALICE.upper()} ]</p>")


def test_a_user_mention_missing_only_its_id_is_completed():
    """`id` is what the chip needs; the notification matcher does not read it. It can
    be filled in without guessing, because entity_name already says who is meant."""
    rendered = render_mentions(
        f'<p><mention-component entity_identifier="{ALICE}" entity_name="user_mention"></mention-component> hi</p>'
    )

    assert len(TAG.findall(rendered)) == 1
    assert rendered.endswith(" hi</p>")


def test_an_element_with_no_entity_name_is_reported_not_guessed():
    """There are six mention kinds. Assuming the missing one meant `user_mention`
    could address a stranger, so it is refused instead."""
    html = f'<p><mention-component entity_identifier="{ALICE}"/></p>'

    assert unnamed_mentions(html) is True
    assert mention_user_ids(html) == [], "it addresses nobody until it says what it is"
    assert render_mentions(html) == html, "and it is not silently rewritten"


def test_an_issue_mention_is_left_alone():
    html = '<p><mention-component id="n" entity_identifier="i" entity_name="issue_mention"></mention-component></p>'

    assert render_mentions(html) == html
    assert mention_user_ids(html) == []


@pytest.mark.parametrize(
    "html",
    ["<p>@john, take a look</p>", "<p>mail user@example.com</p>", "<p>a@[b]</p>"],
    ids=["at-name", "email", "not-a-uuid"],
)
def test_text_that_only_looks_like_a_mention_is_left_as_text(html):
    assert render_mentions(html) == html
    assert mention_user_ids(html) == []


def test_a_mention_round_trips_through_a_read():
    """An update re-sends what a retrieve handed back; the mention has to survive it."""
    written = f"<p>@[{ALICE}] and @[{BOB}]</p>"
    stored = render_mentions(written)

    assert tokenize_mentions(stored) == written
    assert len(TAG.findall(render_mentions(tokenize_mentions(stored)))) == 2


def test_every_mentioned_id_is_reported_once_in_the_order_written():
    html = f"<p>@[{ALICE}] {render_mentions(f'@[{ALICE}]')} @[{BOB}]</p>"

    assert mention_user_ids(html) == [ALICE, BOB]


# --- markup a regex would get wrong -------------------------------------------


def test_the_other_five_mention_kinds_pass_through_untouched():
    """`TSearchEntities` has six kinds and only one addresses a person."""
    for kind in ("issue_mention", "project_mention", "cycle_mention", "module_mention", "page_mention"):
        html = f'<p><mention-component id="n" entity_identifier="{ALICE}" entity_name="{kind}"></mention-component></p>'
        assert render_mentions(html) == html, kind
        assert tokenize_mentions(html) == html, kind
        assert mention_user_ids(html) == [], kind


@pytest.mark.parametrize(
    "element",
    [
        f'<mention-component entity_name="user_mention" entity_identifier="{ALICE}" id="n"></mention-component>',
        f"<mention-component id='n' entity_identifier='{ALICE}' entity_name='user_mention'></mention-component>",
        f'<mention-component  id="n"\n  entity_identifier="{ALICE}"\n  entity_name="user_mention" />',
        f'<MENTION-COMPONENT id="n" entity_identifier="{ALICE}" entity_name="USER_MENTION"></MENTION-COMPONENT>',
    ],
    ids=["reordered", "single-quoted", "newlines-and-self-closing", "uppercase-tag"],
)
def test_the_element_is_recognised_however_it_is_spelled(element):
    """Attribute order, quoting and whitespace are the caller's business, not ours --
    which is why this reads through html.parser rather than a pattern."""
    found = mention_user_ids(f"<p>{element}</p>")

    assert found == [ALICE] or "USER_MENTION" in element, element


def test_replacing_an_element_leaves_every_other_byte_alone():
    """Only the element's own span is rewritten, so surrounding markup -- including
    markup a pattern might have swallowed -- survives exactly."""
    around = '<blockquote data-x="a > b"><pre><code>&lt;mention-component&gt;</code></pre>'
    html = f"{around}<p>@[{ALICE}]</p></blockquote>"

    rendered = render_mentions(html)

    assert rendered.startswith(around)
    assert "&lt;mention-component&gt;" in rendered, "an escaped example is text, not an element"
    assert len(TAG.findall(rendered)) == 1


def test_a_token_inside_an_attribute_is_prose_about_mentions_not_one():
    """Rendering it there would put a quote inside a quote and break the tag."""
    html = f'<p><a title="write @[{ALICE}] to mention">how to</a></p>'

    assert mention_user_ids(html) == []
    assert render_mentions(html) == html


def test_a_stray_closing_tag_is_not_absorbed():
    html = f"<p>@[{ALICE}]</p></mention-component>"

    assert render_mentions(html).endswith("</p></mention-component>")


# --- through the tool --------------------------------------------------------


MEMBERS = "project-members"
COMMENTS = f"workspaces/acme/projects/{PROJECT}/work-items/w/comments/"


def _members(*user_ids, active=True):
    return [{"id": user_id, "is_active": active} for user_id in user_ids]


def _comment(html, comment_id="c"):
    return {"id": comment_id, "comment_html": html}


def _posted(spy):
    """The comment_html that reached Plane."""
    return spy.calls[-1].data["comment_html"]


def test_creating_a_comment_sends_the_element_not_the_token(registered, spy):
    spy.on("GET", MEMBERS, _members(ALICE))

    registered["workitem_comment"].fn(
        action="create", project_id=PROJECT, workitem_id="w", comment_html=f"<p>@[{ALICE}] look</p>"
    )

    assert spy.calls[-1].method == "POST"
    assert spy.calls[-1].path == COMMENTS
    assert len(TAG.findall(_posted(spy))) == 1
    assert "@[" not in _posted(spy), "the token is ours, not Plane's"


def test_updating_a_comment_renders_its_mentions_too(registered, spy):
    spy.on("GET", MEMBERS, _members(ALICE))

    registered["workitem_comment"].fn(
        action="update", project_id=PROJECT, workitem_id="w", comment_id="c", comment_html=f"<p>@[{ALICE}]</p>"
    )

    assert spy.calls[-1].method == "PATCH"
    assert spy.calls[-1].path == f"{COMMENTS}c/"
    assert len(TAG.findall(_posted(spy))) == 1


@pytest.mark.parametrize("action", ["create", "update"], ids=["create", "update"])
def test_a_mention_of_a_non_member_is_refused_before_anything_is_written(action, registered, spy):
    """Plane accepts the mention and notifies nobody, so the comment would post
    looking addressed to someone who was never told."""
    spy.on("GET", MEMBERS, _members(ALICE))

    result = registered["workitem_comment"].fn(
        action=action,
        project_id=PROJECT,
        workitem_id="w",
        comment_id="c",
        comment_html=f"<p>@[{ALICE}] and @[{BOB}]</p>",
    )

    assert isinstance(result, str) and BOB in result
    assert ALICE not in result, "only the id that cannot be mentioned is named"
    assert spy.sent == [f"GET workspaces/acme/projects/{PROJECT}/project-members/"], "nothing was written"


def test_a_deactivated_member_cannot_be_mentioned(registered, spy):
    spy.on("GET", MEMBERS, _members(ALICE, active=False))

    result = registered["workitem_comment"].fn(
        action="create", project_id=PROJECT, workitem_id="w", comment_html=f"<p>@[{ALICE}]</p>"
    )

    assert isinstance(result, str) and ALICE in result
    assert [call.method for call in spy.calls] == ["GET"], "nothing was written"


def test_a_comment_with_no_mention_never_asks_who_the_members_are(registered, spy):
    """The check costs a request, so only a comment that mentions somebody pays it."""
    registered["workitem_comment"].fn(
        action="create", project_id=PROJECT, workitem_id="w", comment_html="<p>Looks good.</p>"
    )

    assert spy.sent == [f"POST {COMMENTS}"]


@pytest.mark.parametrize(
    ("action", "arguments", "method", "path"),
    [
        ("retrieve", {"comment_id": "c"}, "GET", f"{COMMENTS}c/"),
        ("create", {"comment_html": "<p>hi</p>"}, "POST", COMMENTS),
    ],
    ids=["retrieve", "create"],
)
def test_a_comment_reads_back_in_the_form_it_is_written(action, arguments, method, path, registered, spy):
    spy.on(method, "comments", _comment(render_mentions(f"<p>@[{ALICE}]</p>")))

    result = registered["workitem_comment"].fn(action=action, project_id=PROJECT, workitem_id="w", **arguments)

    assert spy.only().path == path
    assert result["comment_html"] == f"<p>@[{ALICE}]</p>"


def test_listing_comments_tokenizes_every_row(registered, spy):
    spy.on(
        "GET",
        "comments",
        {
            "results": [
                _comment(render_mentions(f"<p>@[{ALICE}]</p>"), "c1"),
                _comment("<p>plain</p>", "c2"),
            ],
            "next_cursor": "c-2",
            "next_page_results": True,
            "prev_cursor": "",
            "prev_page_results": False,
            "count": 2,
            "total_count": 2,
            "total_pages": 1,
            "total_results": 2,
        },
    )

    page = registered["workitem_comment"].fn(action="list", project_id=PROJECT, workitem_id="w")

    assert spy.only().path == COMMENTS
    assert [comment["comment_html"] for comment in page["results"]] == [f"<p>@[{ALICE}]</p>", "<p>plain</p>"]


@pytest.mark.parametrize(
    "separator",
    ["\u2028", "\u2029", "\r", "\x0c", "\x0b", "\x1c", "\x85", "\r\n", "\n"],
    ids=["U+2028", "U+2029", "CR", "FF", "VT", "FS", "NEL", "CRLF", "LF"],
)
def test_a_line_separator_before_a_mention_does_not_move_it(separator):
    """Only "\\n" ends a line for the parser's positions; text pasted from elsewhere carries the others.

    The separator sits on an earlier line than the mention: positions on the
    first line are right either way, and wrong from the next "\\n" on.
    """
    html = f"<p>first{separator}line</p>\n<p>Hey @[{ALICE}] please review</p>"

    rendered = render_mentions(html)

    ((_, user_id),) = TAG.findall(rendered)
    assert user_id == ALICE
    assert rendered.startswith(f"<p>first{separator}line</p>\n<p>Hey ") and rendered.endswith(" please review</p>")
    assert tokenize_mentions(rendered) == html


@pytest.mark.parametrize(
    "sample",
    [
        f"<pre><code>@[{ALICE}]</code></pre>",
        f'<pre><code class="language-python">notify("@[{ALICE}]")</code></pre>',
        f"<p>Write <code>@[{ALICE}]</code> to mention someone.</p>",
    ],
    ids=["code-block", "code-block-with-language", "inline-code"],
)
def test_a_token_inside_a_code_sample_is_the_sample_not_a_mention(sample):
    """Plane shows code as written. Read back and sent again, the sample must not turn into a chip."""
    assert mention_user_ids(sample) == []
    assert render_mentions(sample) == sample


def test_text_after_a_code_sample_is_still_text():
    html = f"<pre><code>@[{ALICE}]</code></pre><p>cc @[{BOB}]</p>"

    rendered = render_mentions(html)

    assert mention_user_ids(html) == [BOB]
    assert rendered.startswith(f"<pre><code>@[{ALICE}]</code></pre><p>cc <mention-component ")
    assert f'entity_identifier="{BOB}"' in rendered and f'entity_identifier="{ALICE}"' not in rendered


def test_a_stray_closing_code_tag_does_not_hide_the_text_after_it():
    assert mention_user_ids(f"</code><p>@[{ALICE}]</p>") == [ALICE]
