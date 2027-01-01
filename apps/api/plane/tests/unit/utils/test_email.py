# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import re
import smtplib
import socket
import ssl
import threading
import time
from contextlib import suppress

import pytest
from django.core.mail import EmailMessage, get_connection

from plane.utils import email as email_utils
from plane.utils.email import generate_plain_text_from_html, is_temporary_email_error, open_mail_connection


@pytest.mark.unit
class TestGeneratePlainTextFromHtml:
    """Covers the HTML-to-plain-text conversion used for the text/plain part of emails."""

    def test_decodes_escaped_query_separators_in_invitation_urls(self):
        """The copy-paste fallback link must keep `&` so query params survive."""
        url = "https://example.com/workspace-invitations/?invitation_id=abc&slug=acme&token=xyz"
        html_content = f"""
        <p>If the button doesn't work, copy and paste this link into your browser:</p>
        <a href="{url.replace("&", "&amp;")}">
          <span>{url.replace("&", "&amp;")}</span>
        </a>
        """

        text_content = generate_plain_text_from_html(html_content)

        assert "&amp;" not in text_content
        assert "amp;slug" not in text_content
        assert url in text_content

    def test_decodes_common_entities(self):
        """Named and numeric character references should not leak into plain text."""
        html_content = "<p>Ren&eacute;&#39;s workspace &lt;tag&gt; &amp; more &nbsp;here</p>"

        text_content = generate_plain_text_from_html(html_content)

        assert "René's workspace <tag> & more" in text_content
        assert "&eacute;" not in text_content
        assert "&#39;" not in text_content
        assert "&nbsp;" not in text_content

    def test_strips_style_blocks_and_tags(self):
        html_content = """
        <style>p { color: red; }</style>
        <p>Hello <strong>world</strong></p>
        """

        text_content = generate_plain_text_from_html(html_content)

        assert "color: red" not in text_content
        assert "<p>" not in text_content
        assert "Hello world" in text_content

    def test_collapses_excessive_blank_lines_and_pads_output(self):
        html_content = "<p>First</p>\n\n\n\n<p>Second</p>"

        text_content = generate_plain_text_from_html(html_content)

        assert "\n\n\n" not in text_content.strip()
        assert text_content.startswith("\n\n")
        assert text_content.endswith("\n\n")

    @pytest.mark.parametrize(
        "html_content",
        [
            "<style>a{}</style><p>Hi</p>",
            "<STYLE type='text/css'>\na{}\n</Style><p>Hi</p><style>b{}</style>tail",
            "<style>a{}</style><style>unclosed <p>Hi</p>",
            "<style><style>a{}</style></style>",
            "<style</style>x</style>",
            "<styles>a{}</style><style",
            "<p>Hi</p>" + "<style" * 50,
        ],
    )
    def test_style_block_removal_matches_reference_regex(self, html_content):
        """Linear style stripping keeps the result of the original non-greedy regex."""
        expected = re.sub(r"<style[^>]*>.*?</style>", "", html_content, flags=re.DOTALL | re.IGNORECASE)

        assert email_utils._remove_style_blocks(html_content) == expected

    def test_style_removal_scales_linearly(self):
        """Style removal runs in linear time on large input."""
        html_content = "<p>" + "<style-x>" * 11000 + "</p>"

        start = time.perf_counter()
        text_content = generate_plain_text_from_html(html_content)

        assert time.perf_counter() - start < 1
        assert text_content == "\n\n\n\n"


@pytest.mark.unit
class TestIsTemporaryEmailError:
    @pytest.mark.parametrize(
        "error",
        [
            ConnectionRefusedError(),
            TimeoutError(),
            socket.gaierror(),
            smtplib.SMTPServerDisconnected(),
            smtplib.SMTPConnectError(421, b"too many connections"),
            smtplib.SMTPAuthenticationError(454, b"temporary authentication failure"),
            smtplib.SMTPDataError(451, b"try again later"),
            smtplib.SMTPRecipientsRefused({"a@plane.so": (450, b"greylisted")}),
        ],
        ids=repr,
    )
    def test_unreachable_server_and_4xx_answers_are_temporary(self, error):
        assert is_temporary_email_error(error)

    @pytest.mark.parametrize(
        "error",
        [
            smtplib.SMTPAuthenticationError(535, b"bad credentials"),
            smtplib.SMTPSenderRefused(550, b"not allowed", "team@plane.so"),
            smtplib.SMTPRecipientsRefused({"a@plane.so": (550, b"no such user")}),
            smtplib.SMTPNotSupportedError(),
            ssl.SSLCertVerificationError(),
            ValueError(),
        ],
        ids=repr,
    )
    def test_refusals_and_wrong_settings_are_permanent(self, error):
        assert not is_temporary_email_error(error)


@pytest.mark.unit
class TestOpenMailConnection:
    @pytest.fixture
    def slow_server(self):
        """An SMTP server that greets after `greeting` seconds and confirms an email after `confirm` seconds."""
        listener = socket.create_server(("127.0.0.1", 0))
        received = []

        def _serve(greeting, confirm):
            client, _ = listener.accept()
            # The client may hang up first
            with suppress(OSError), client, client.makefile("rwb", buffering=0) as stream:
                time.sleep(greeting)
                stream.write(b"220 ready\r\n")
                while line := stream.readline():
                    if line.upper().startswith(b"DATA"):
                        stream.write(b"354 go ahead\r\n")
                        while stream.readline() != b".\r\n":
                            pass
                        received.append(line)
                        time.sleep(confirm)
                    stream.write(b"250 ok\r\n")

        def _start(greeting=0, confirm=0):
            threading.Thread(target=_serve, args=(greeting, confirm), daemon=True).start()
            return get_connection(
                "django.core.mail.backends.smtp.EmailBackend", host="127.0.0.1", port=listener.getsockname()[1]
            )

        yield _start, received
        listener.close()

    def test_email_confirmed_late_is_not_an_error(self, slow_server, monkeypatch):
        start, received = slow_server
        monkeypatch.setattr(email_utils, "CONNECT_TIMEOUT", 0.3)
        connection = start(confirm=0.6)

        with open_mail_connection(connection):
            sent = EmailMessage("Hi", "Hello", "a@plane.so", ["b@plane.so"], connection=connection).send()

        assert sent == 1
        assert len(received) == 1

    def test_server_that_never_greets_times_out(self, slow_server, monkeypatch):
        start, _ = slow_server
        monkeypatch.setattr(email_utils, "CONNECT_TIMEOUT", 0.1)

        with pytest.raises((OSError, smtplib.SMTPException)) as error:
            with open_mail_connection(start(greeting=0.5)):
                pytest.fail("connected")

        assert is_temporary_email_error(error.value)
