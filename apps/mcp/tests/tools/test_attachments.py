# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The attachment actions the dispatch smoke test cannot reach.

read, download_url and upload_from_url all need attachment metadata to exist and
an outbound fetch to succeed, so they get explicit answers and stubs here. The image channel
is the reason: `read` must return an Image for an image and a str for text, and
a regression that collapsed both to str would pass every other test in this
suite.
"""

from __future__ import annotations

import io
import socket
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests
import urllib3
from fastmcp.utilities.types import Image
from mcp.types import TextContent

from plane_mcp.tools import workitem_attachment as module

PROJECT = "project-1"
WORK_ITEM = "work-item-1"
ATTACHMENT = "attachment-1"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
ATTACHMENTS = f"workspaces/acme/projects/{PROJECT}/work-items/{WORK_ITEM}/attachments/"
ASSET = "asset-1"
STORAGE_URL = "https://storage.example.com/uploads"
STORAGE_FIELDS = {"key": "uploads/abc/diagram.png", "policy": "p0licy", "x-amz-signature": "s1g"}
SIGNED_URL = "http://storage.invalid/files/diagram.png?sig=abc"
PUBLIC_IP = "8.8.8.8"  # genuinely globally-routable -- these are mocked tests, no real network call happens

_PROXY_ENV_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy")


@pytest.fixture(autouse=True)
def _clear_proxy_env(monkeypatch):
    """A CI runner's own HTTP_PROXY/HTTPS_PROXY/NO_PROXY cannot be allowed to
    silently flip any test in this file onto the proxy code path -- the
    proxy tests below opt back in explicitly via monkeypatch.setenv.
    """
    for var in _PROXY_ENV_VARS:
        monkeypatch.delenv(var, raising=False)


class _Response:
    """A `requests` streamed response from file storage."""

    def __init__(self, content: bytes, headers: dict[str, str] | None = None, status_code: int = 200) -> None:
        self.content = content
        self.headers = headers or {}
        self.status_code = status_code
        body = io.BytesIO(content)
        self.raw = SimpleNamespace(read1=lambda amt, decode_content=None: body.read1(amt))

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *exc) -> None:
        return None


def _fake_urlopen(status: int, headers: dict[str, str], content: bytes):
    """A stand-in for urllib3's ConnectionPool.urlopen -- the connection-layer
    boundary fetch_validated_get's tests mock against, not the function under
    test itself.
    """

    def fake(self, method: str, url: str, *args, **kwargs):
        return SimpleNamespace(
            status=status,
            headers=dict(headers),
            read1=io.BytesIO(content).read1,
            release_conn=lambda: None,
        )

    return fake


def _attachment(name: str, content_type: str, size: int = len(PNG)) -> dict:
    return {"id": ATTACHMENT, "attributes": {"name": name, "type": content_type, "size": size}, "is_uploaded": False}


@pytest.fixture
def attachment_tool(registered, spy, monkeypatch):
    """The tool, with attachment metadata present and the network stubbed out."""
    spy.on("GET", rf"/attachments/{ATTACHMENT}/$", None, status=302, headers={"Location": SIGNED_URL})

    def stub(name: str, content_type: str, payload: bytes = PNG):
        spy.on("GET", r"/attachments/$", [_attachment(name, content_type)])
        monkeypatch.setattr(requests, "get", lambda *a, **k: _Response(payload, {"Content-Type": content_type}))

    return registered["workitem_attachment"].fn, spy, stub


@pytest.fixture
def storage_posts(spy, monkeypatch):
    """The upload's three steps stubbed: Plane's create and confirm answers, and the
    storage POST, whose requests are collected as `(url, kwargs)`.
    """
    created = {
        "upload_data": {"url": STORAGE_URL, "fields": dict(STORAGE_FIELDS)},
        "asset_id": ASSET,
        "attachment": _attachment("diagram.png", "image/png"),
    }
    spy.on("POST", r"/attachments/$", created, status=201)
    posts: list[tuple[str, dict]] = []

    def post(url, **kwargs):
        posts.append((url, kwargs))
        response = requests.Response()
        response.status_code = 204
        return response

    monkeypatch.setattr(requests, "post", post)
    return posts


def _resolves_publicly(monkeypatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo_resolves_publicly)


def _serves_png(monkeypatch) -> None:
    _resolves_publicly(monkeypatch)
    monkeypatch.setattr(urllib3.HTTPSConnectionPool, "urlopen", _fake_urlopen(200, {"Content-Type": "image/png"}, PNG))


UPLOADED = {
    "id": ATTACHMENT,
    "attributes": {"name": "diagram.png", "type": "image/png", "size": len(PNG)},
    "is_uploaded": True,
    "name": "diagram.png",
    "size": len(PNG),
    "content_type": "image/png",
}


def test_list_returns_the_attachments_of_the_work_item(attachment_tool):
    tool, spy, _ = attachment_tool
    spy.on("GET", r"/attachments/$", [_attachment("diagram.png", "image/png")])

    result = tool(action="list", project_id=PROJECT, workitem_id=WORK_ITEM)

    call = spy.only()
    assert (call.method, call.path, call.params) == ("GET", ATTACHMENTS, None)
    assert [a["id"] for a in result] == [ATTACHMENT]
    assert result[0]["name"] == "diagram.png"
    assert result[0]["content_type"] == "image/png"


def test_an_attachment_list_that_is_not_a_list_is_empty(attachment_tool):
    tool, spy, _ = attachment_tool
    spy.on("GET", r"/attachments/$", {"detail": "unexpected"})

    assert tool(action="list", project_id=PROJECT, workitem_id=WORK_ITEM) == []


def test_read_treats_an_attachment_list_that_is_not_a_list_as_empty(attachment_tool):
    tool, spy, _ = attachment_tool
    spy.on("GET", r"/attachments/$", {"detail": "unexpected"})

    with pytest.raises(ValueError, match="not found on work item"):
        tool(action="read", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)


def test_a_failed_attachment_list_is_reported_with_its_status(attachment_tool):
    tool, spy, _ = attachment_tool
    spy.on("GET", r"/attachments/$", {"error": "boom"}, status=500)

    with pytest.raises(ValueError, match=r"Failed to fetch attachment metadata: HTTP 500 - \{'error': 'boom'\}"):
        tool(action="read", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)


def test_read_returns_an_image_for_an_image(attachment_tool):
    tool, _, stub = attachment_tool
    stub("diagram.png", "image/png")

    result = tool(action="read", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)

    assert isinstance(result, Image)
    assert result._mime_type == "image/png"


def test_read_returns_text_for_a_text_file(attachment_tool):
    tool, _, stub = attachment_tool
    stub("notes.md", "text/markdown", b"# Notes\nbody")

    result = tool(action="read", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)

    # A content block: a bare string from a tool is a refusal, and a file can begin with "Error:".
    assert result == TextContent(type="text", text="# Notes\nbody")


def test_read_refuses_an_unsupported_type_and_points_at_download_url(attachment_tool):
    tool, _, stub = attachment_tool
    stub("spec.pdf", "application/pdf")

    with pytest.raises(ValueError, match="download_url"):
        tool(action="read", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)


def test_read_refuses_a_file_over_the_limit(attachment_tool):
    tool, _, stub = attachment_tool
    stub("huge.png", "image/png", b"\x00" * (module.IMAGE_READ_LIMIT + 1))

    with pytest.raises(ValueError, match="exceeds"):
        tool(action="read", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)


def test_download_url_returns_the_link_and_the_name(attachment_tool):
    tool, _, stub = attachment_tool
    stub("spec.pdf", "application/pdf")

    result = tool(action="download_url", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)

    assert result == {
        "download_url": SIGNED_URL,
        "attachment_id": ATTACHMENT,
        "name": "spec.pdf",
    }


def test_download_url_takes_the_link_from_the_redirect_without_following_it(attachment_tool):
    tool, spy, stub = attachment_tool
    stub("spec.pdf", "application/pdf")

    tool(action="download_url", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)

    assert spy.sent == [f"GET {ATTACHMENTS}", f"GET {ATTACHMENTS}{ATTACHMENT}/"]
    assert spy.calls[0].allow_redirects is True
    assert spy.calls[1].allow_redirects is False


def test_download_url_reports_an_error_answer_instead_of_a_redirect(attachment_tool):
    tool, spy, stub = attachment_tool
    stub("spec.pdf", "application/pdf")
    spy.on("GET", rf"/attachments/{ATTACHMENT}/$", {"error": "Asset not uploaded"}, status=400)

    with pytest.raises(ValueError, match=r"Failed to get download URL: HTTP 400 - \{'error': 'Asset not uploaded'\}"):
        tool(action="download_url", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)


def test_read_reports_an_error_answer_instead_of_a_redirect(attachment_tool):
    tool, spy, stub = attachment_tool
    stub("diagram.png", "image/png")
    spy.on("GET", rf"/attachments/{ATTACHMENT}/$", {"error": "gone"}, status=404)

    with pytest.raises(ValueError, match=r"Failed to get download URL: HTTP 404"):
        tool(action="read", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)


def test_read_fetches_the_signed_link_the_redirect_gave(attachment_tool, monkeypatch):
    tool, _, stub = attachment_tool
    stub("diagram.png", "image/png")
    fetched: list[str] = []

    def get(url, **kwargs):
        fetched.append(url)
        return _Response(PNG, {"Content-Type": "image/png"})

    monkeypatch.setattr(requests, "get", get)

    tool(action="read", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)

    assert fetched == [SIGNED_URL]


def test_delete_sends_a_delete_to_the_attachment(attachment_tool):
    tool, spy, _ = attachment_tool

    result = tool(action="delete", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)

    assert result is None
    call = spy.only()
    assert (call.method, call.path) == ("DELETE", f"{ATTACHMENTS}{ATTACHMENT}/")


def test_upload_from_url_rejects_a_private_address(attachment_tool):
    """The SSRF guard: the server performs this fetch, so it must not reach the LAN."""
    tool, spy, _ = attachment_tool

    with pytest.raises(ValueError):
        tool(
            action="upload_from_url",
            project_id=PROJECT,
            workitem_id=WORK_ITEM,
            url="http://169.254.169.254/latest/meta-data/",
        )
    assert not spy.calls


def test_upload_from_url_rejects_a_6to4_encoded_metadata_address(attachment_tool):
    """169.254.169.254 (cloud metadata) embedded in a 6to4 (2002::/16) IPv6
    literal must be unwrapped and rejected, not waved through just because
    the outer address isn't itself in PRIVATE_NETWORKS.
    """
    tool, spy, _ = attachment_tool

    with pytest.raises(ValueError):
        tool(
            action="upload_from_url",
            project_id=PROJECT,
            workitem_id=WORK_ITEM,
            url="http://[2002:a9fe:a9fe::1]/latest/meta-data/",
        )
    assert not spy.calls


def test_upload_from_url_rejects_a_nat64_encoded_metadata_address(attachment_tool):
    """Same bypass class as the 6to4 case, via the NAT64 (64:ff9b::/96) range."""
    tool, spy, _ = attachment_tool

    with pytest.raises(ValueError):
        tool(
            action="upload_from_url",
            project_id=PROJECT,
            workitem_id=WORK_ITEM,
            url="http://[64:ff9b::a9fe:a9fe]/latest/meta-data/",
        )
    assert not spy.calls


def test_upload_from_url_sends_the_fetched_bytes(attachment_tool, storage_posts, monkeypatch):
    """Happy path through the new fetch_validated_get call path: a legitimate
    public-URL upload must keep working unaffected by the SSRF fix.
    """
    tool, spy, _ = attachment_tool
    _serves_png(monkeypatch)

    result = tool(
        action="upload_from_url",
        project_id=PROJECT,
        workitem_id=WORK_ITEM,
        url="https://example.com/diagram.png",
    )

    create = spy.calls[0]
    assert (create.method, create.path) == ("POST", ATTACHMENTS)
    assert create.data == {"name": "diagram.png", "type": "image/png", "size": len(PNG)}
    ((_, kwargs),) = storage_posts
    assert kwargs["files"]["file"][1] == PNG
    assert result == UPLOADED


def test_the_upload_sends_the_file_to_storage_with_the_presigned_fields(attachment_tool, storage_posts, monkeypatch):
    tool, _, _ = attachment_tool
    _serves_png(monkeypatch)

    tool(
        action="upload_from_url",
        project_id=PROJECT,
        workitem_id=WORK_ITEM,
        url="https://example.com/x.png",
        name="n.png",
    )

    ((url, kwargs),) = storage_posts
    assert url == STORAGE_URL
    assert kwargs["data"] == STORAGE_FIELDS
    assert kwargs["files"] == {"file": ("n.png", PNG, "image/png")}


def test_the_upload_creates_then_stores_then_confirms_on_the_asset_the_create_answered(
    attachment_tool, storage_posts, monkeypatch
):
    tool, spy, _ = attachment_tool
    _serves_png(monkeypatch)
    order: list[str] = []
    created = {
        "upload_data": {"url": STORAGE_URL, "fields": {}},
        "asset_id": "asset-from-create",
        "attachment": _attachment("d.png", "image/png"),
    }

    def answer(label: str, body):
        def respond(call):
            order.append(label)
            return body

        return respond

    spy.on("POST", r"/attachments/$", answer("create", created), status=201)
    spy.on("PATCH", r"/attachments/", answer("confirm", {}))
    stored = requests.post
    monkeypatch.setattr(requests, "post", lambda url, **kw: (order.append("storage"), stored(url, **kw))[1])

    tool(action="upload_from_url", project_id=PROJECT, workitem_id=WORK_ITEM, url="https://example.com/d.png")

    assert order == ["create", "storage", "confirm"]
    assert spy.sent == [f"POST {ATTACHMENTS}", f"PATCH {ATTACHMENTS}asset-from-create/"]
    assert spy.calls[1].data == {"is_uploaded": True}


def test_a_storage_error_stops_the_upload_before_it_is_confirmed(attachment_tool, storage_posts, monkeypatch):
    tool, spy, _ = attachment_tool
    _serves_png(monkeypatch)

    def refuse(url, **kwargs):
        response = requests.Response()
        response.status_code = 403
        return response

    monkeypatch.setattr(requests, "post", refuse)

    # Storage's own answer, by status: raised as an HTTP error it would be reported as Plane being unreachable.
    with pytest.raises(ValueError, match="Failed to upload attachment: file storage refused the upload with HTTP 403"):
        tool(action="upload_from_url", project_id=PROJECT, workitem_id=WORK_ITEM, url="https://example.com/d.png")

    assert spy.sent == [f"POST {ATTACHMENTS}"]


def test_storage_that_cannot_be_reached_stops_the_upload_and_keeps_the_signed_address_out(
    attachment_tool, storage_posts, monkeypatch, caplog
):
    tool, spy, _ = attachment_tool
    _serves_png(monkeypatch)

    def unreachable(url, **kwargs):
        raise requests.ConnectionError(
            "HTTPSConnectionPool(host='storage.example.com', port=443): refused /uploads?X-Amz-Signature=s3cret"
        )

    monkeypatch.setattr(requests, "post", unreachable)

    with pytest.raises(ValueError, match="file storage could not be reached") as raised:
        tool(action="upload_from_url", project_id=PROJECT, workitem_id=WORK_ITEM, url="https://example.com/d.png")

    assert spy.sent == [f"POST {ATTACHMENTS}"], "the record must not be marked uploaded"
    assert "s3cret" not in str(raised.value) and "s3cret" not in caplog.text
    (warning,) = [record for record in caplog.records if record.levelname == "WARNING"]
    assert warning.args == ("storage.example.com", "ConnectionError"), "the operator still needs to see where it failed"


def test_a_url_that_cannot_be_fetched_is_not_repeated_in_the_error(attachment_tool, monkeypatch):
    """The URL can be a presigned link, and a tool's error text is logged whatever LOG_PAYLOADS says."""
    tool, spy, _ = attachment_tool
    _resolves_publicly(monkeypatch)
    monkeypatch.setattr(urllib3.HTTPSConnectionPool, "urlopen", _fake_urlopen(404, {}, b""))

    with pytest.raises(ValueError) as raised:
        tool(
            action="upload_from_url",
            project_id=PROJECT,
            workitem_id=WORK_ITEM,
            url="https://files.example.com/report.pdf?X-Amz-Signature=s3cret",
        )

    assert "HTTP 404" in str(raised.value)
    assert "s3cret" not in str(raised.value) and "files.example.com" not in str(raised.value)
    assert not spy.calls


def test_a_refused_create_is_reported_with_its_status(attachment_tool, storage_posts, monkeypatch):
    tool, spy, _ = attachment_tool
    _serves_png(monkeypatch)
    spy.on("POST", r"/attachments/$", {"error": "Storage quota exceeded"}, status=400)

    with pytest.raises(
        ValueError, match=r"Failed to upload attachment: HTTP 400 - \{'error': 'Storage quota exceeded'\}"
    ):
        tool(action="upload_from_url", project_id=PROJECT, workitem_id=WORK_ITEM, url="https://example.com/d.png")

    assert not storage_posts


def test_upload_from_url_sends_the_port_in_the_host_header(attachment_tool, storage_posts, monkeypatch):
    """RFC 9110: a non-default port must survive into the Host header, not just
    the connection's actual port.
    """
    tool, _, _ = attachment_tool
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC_IP, port or 0))],
    )
    captured_headers: dict[str, str] = {}

    def fake_urlopen(self, method, url, *args, **kwargs):
        captured_headers.update(kwargs.get("headers") or {})
        return SimpleNamespace(
            status=200,
            headers={"Content-Type": "image/png"},
            read1=io.BytesIO(PNG).read1,
            release_conn=lambda: None,
        )

    monkeypatch.setattr(urllib3.HTTPSConnectionPool, "urlopen", fake_urlopen)

    tool(
        action="upload_from_url",
        project_id=PROJECT,
        workitem_id=WORK_ITEM,
        url="https://files.example.com:8443/diagram.png",
    )

    assert captured_headers["Host"] == "files.example.com:8443"


def test_upload_rejects_dns_rebinding(attachment_tool, monkeypatch):
    """The TOCTOU this fix closes: a hostname resolving publicly at
    validation time and privately moments later must not reach the private
    address -- there is no second, independent lookup left to exploit.
    """
    tool, spy, _ = attachment_tool
    hostname = "rebinding.example.com"
    calls: list[str] = []

    def fake_getaddrinfo(host, port, *args, **kwargs):
        calls.append(host)
        ip = PUBLIC_IP if calls.count(host) == 1 else "169.254.169.254"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port or 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    # The connection layer: fails deterministically, with no real networking
    # involved, so the only thing under test is how many times DNS was asked.
    monkeypatch.setattr(
        urllib3.util.connection,
        "create_connection",
        lambda *a, **k: (_ for _ in ()).throw(OSError("connection refused (test stub)")),
    )

    with pytest.raises(ValueError):
        tool(
            action="upload_from_url",
            project_id=PROJECT,
            workitem_id=WORK_ITEM,
            url=f"http://{hostname}/file.png",
        )

    assert calls.count(hostname) == 1
    assert not spy.calls


def test_upload_rejects_redirect_to_private_ip(attachment_tool, monkeypatch):
    """Mechanism 2: a redirect from an initially-valid public URL to a
    private/reserved address must be rejected, not followed.
    """
    tool, spy, _ = attachment_tool
    real_getaddrinfo = socket.getaddrinfo

    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host == "redirect.example.com":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC_IP, port or 0))]
        # Anything else (e.g. the literal redirect-target IP) resolves for real --
        # a literal IP never touches the network, so this stays hermetic.
        return real_getaddrinfo(host, port, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(
        urllib3.HTTPConnectionPool,
        "urlopen",
        _fake_urlopen(302, {"Location": "http://169.254.169.254/latest/meta-data/"}, b""),
    )

    with pytest.raises(ValueError):
        tool(
            action="upload_from_url",
            project_id=PROJECT,
            workitem_id=WORK_ITEM,
            url="http://redirect.example.com/file.png",
        )

    assert not spy.calls


def _fake_getaddrinfo_resolves_publicly(host, port, *args, **kwargs):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC_IP, port or 0))]


def test_upload_rejects_a_response_whose_declared_length_exceeds_the_limit(attachment_tool, monkeypatch):
    """Content-Length over the limit must be rejected on the header alone,
    never by buffering the body first -- the direct and proxy paths share
    this check through one helper, so covering this path covers both.
    """
    tool, spy, _ = attachment_tool
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo_resolves_publicly)
    read_mock = Mock()
    monkeypatch.setattr(
        urllib3.HTTPSConnectionPool,
        "urlopen",
        lambda self, method, url, *a, **k: SimpleNamespace(
            status=200,
            headers={"Content-Type": "image/png", "Content-Length": str(module.UPLOAD_SIZE_LIMIT + 1)},
            read1=read_mock,
            release_conn=lambda: None,
        ),
    )

    with pytest.raises(ValueError, match="exceeds"):
        tool(
            action="upload_from_url",
            project_id=PROJECT,
            workitem_id=WORK_ITEM,
            url="https://example.com/huge.png",
        )

    read_mock.assert_not_called()
    assert not spy.calls


def test_upload_rejects_a_body_exceeding_the_limit_with_no_declared_length(attachment_tool, monkeypatch):
    """The lying-or-silent-server case: no (or an understated) Content-Length
    must not let an oversized body through, and the read itself must be
    bounded (amt=max_bytes + 1), never an unbounded `.read()`.
    """
    tool, spy, _ = attachment_tool
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo_resolves_publicly)
    read_mock = Mock(side_effect=io.BytesIO(b"\x00" * (module.UPLOAD_SIZE_LIMIT + 1)).read1)
    monkeypatch.setattr(
        urllib3.HTTPSConnectionPool,
        "urlopen",
        lambda self, method, url, *a, **k: SimpleNamespace(
            status=200,
            headers={"Content-Type": "image/png"},
            read1=read_mock,
            release_conn=lambda: None,
        ),
    )

    with pytest.raises(ValueError, match="exceeds"):
        tool(
            action="upload_from_url",
            project_id=PROJECT,
            workitem_id=WORK_ITEM,
            url="https://example.com/huge.png",
        )

    assert sum(call.args[0] for call in read_mock.call_args_list) == module.UPLOAD_SIZE_LIMIT + 1, (
        "the reads together must ask for one byte past the limit and no more"
    )
    assert not spy.calls


def test_upload_from_url_proxy_set_routes_through_proxy(attachment_tool, storage_posts, monkeypatch):
    """HTTPS_PROXY set: the fetch must go through urllib3.ProxyManager, never
    the direct pinned-IP path, and must never perform a DNS lookup for the
    target host -- once a proxy is selected it is the sole SSRF control.
    """
    tool, _, _ = attachment_tool
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example.com:8080")

    getaddrinfo_calls: list[str] = []

    def fake_getaddrinfo(host, port, *args, **kwargs):
        getaddrinfo_calls.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC_IP, port or 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    direct_calls: list[bool] = []

    def fake_direct_urlopen(self, method, url, *args, **kwargs):
        direct_calls.append(True)
        return SimpleNamespace(
            status=200, headers={"Content-Type": "image/png"}, read1=io.BytesIO(PNG).read1, release_conn=lambda: None
        )

    monkeypatch.setattr(urllib3.HTTPSConnectionPool, "urlopen", fake_direct_urlopen)
    monkeypatch.setattr(urllib3.ProxyManager, "urlopen", _fake_urlopen(200, {"Content-Type": "image/png"}, PNG))

    result = tool(
        action="upload_from_url",
        project_id=PROJECT,
        workitem_id=WORK_ITEM,
        url="https://example.com/diagram.png",
    )

    assert not direct_calls
    assert not getaddrinfo_calls
    assert result == UPLOADED


def test_upload_from_url_no_proxy_excludes_host_falls_back_to_direct(attachment_tool, storage_posts, monkeypatch):
    """HTTPS_PROXY is set, but NO_PROXY matches the target host: the
    existing pinned-IP direct path must still run, not the proxy.
    """
    tool, _, _ = attachment_tool
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example.com:8080")
    monkeypatch.setenv("NO_PROXY", "example.com")

    getaddrinfo_calls: list[str] = []

    def fake_getaddrinfo(host, port, *args, **kwargs):
        getaddrinfo_calls.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC_IP, port or 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    direct_calls: list[str] = []

    def fake_direct_urlopen(self, method, url, *args, **kwargs):
        direct_calls.append(self.host)
        return SimpleNamespace(
            status=200, headers={"Content-Type": "image/png"}, read1=io.BytesIO(PNG).read1, release_conn=lambda: None
        )

    monkeypatch.setattr(urllib3.HTTPSConnectionPool, "urlopen", fake_direct_urlopen)

    proxy_calls: list[bool] = []
    monkeypatch.setattr(urllib3.ProxyManager, "urlopen", lambda self, *a, **k: proxy_calls.append(True))

    result = tool(
        action="upload_from_url",
        project_id=PROJECT,
        workitem_id=WORK_ITEM,
        url="https://example.com/diagram.png",
    )

    assert getaddrinfo_calls == ["example.com"]
    assert direct_calls == [PUBLIC_IP]
    assert not proxy_calls
    assert result == UPLOADED


def test_upload_from_url_reevaluates_proxy_selection_per_hop(attachment_tool, storage_posts, monkeypatch):
    """Each redirect hop re-selects its own proxy: hop 1 is NO_PROXY-excluded
    (direct), the redirect target is not (proxied) -- catches proxy
    selection getting hoisted out of the per-hop loop.
    """
    tool, _, _ = attachment_tool
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example.com:8080")
    monkeypatch.setenv("NO_PROXY", "hop1.example.com")

    getaddrinfo_calls: list[str] = []

    def fake_getaddrinfo(host, port, *args, **kwargs):
        getaddrinfo_calls.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC_IP, port or 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(
        urllib3.HTTPSConnectionPool,
        "urlopen",
        _fake_urlopen(302, {"Location": "https://hop2.example.com/file2"}, b""),
    )

    proxy_urls: list[str] = []

    def fake_proxy_urlopen(self, method, url, *args, **kwargs):
        proxy_urls.append(url)
        return SimpleNamespace(
            status=200, headers={"Content-Type": "image/png"}, read1=io.BytesIO(PNG).read1, release_conn=lambda: None
        )

    monkeypatch.setattr(urllib3.ProxyManager, "urlopen", fake_proxy_urlopen)

    result = tool(
        action="upload_from_url",
        project_id=PROJECT,
        workitem_id=WORK_ITEM,
        url="https://hop1.example.com/file",
    )

    assert getaddrinfo_calls == ["hop1.example.com"]
    assert proxy_urls == ["https://hop2.example.com/file2"]
    assert result == UPLOADED


def test_upload_from_url_proxy_rejects_an_ip_literal_private_address(attachment_tool, monkeypatch):
    """An IP-literal host needs no DNS lookup to classify, so it carries none
    of the split-horizon-DNS justification the proxy path relies on to skip
    validation -- it must still be rejected before any proxy delegation.
    """
    tool, spy, _ = attachment_tool
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example.com:8080")

    proxy_calls: list[bool] = []
    monkeypatch.setattr(urllib3.ProxyManager, "urlopen", lambda self, *a, **k: proxy_calls.append(True))

    with pytest.raises(ValueError):
        tool(
            action="upload_from_url",
            project_id=PROJECT,
            workitem_id=WORK_ITEM,
            url="https://169.254.169.254/latest/meta-data/",
        )

    assert not proxy_calls
    assert not spy.calls


def test_upload_from_url_preserves_matrix_params_in_the_request_path(attachment_tool, storage_posts, monkeypatch):
    """urlsplit (not urlparse) must rebuild the direct-path request target --
    urlparse splits a trailing ';params' segment off the path into `.params`,
    which would otherwise be silently dropped from the outgoing request.
    """
    tool, _, _ = attachment_tool
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC_IP, port or 0))],
    )

    captured_paths: list[str] = []

    def fake_urlopen(self, method, path, *args, **kwargs):
        captured_paths.append(path)
        return SimpleNamespace(
            status=200, headers={"Content-Type": "image/png"}, read1=io.BytesIO(PNG).read1, release_conn=lambda: None
        )

    monkeypatch.setattr(urllib3.HTTPSConnectionPool, "urlopen", fake_urlopen)

    tool(
        action="upload_from_url",
        project_id=PROJECT,
        workitem_id=WORK_ITEM,
        url="https://example.com/file.png;v=2?sig=x",
    )

    assert captured_paths == ["/file.png;v=2?sig=x"]


def test_a_finished_upload_is_reported_as_uploaded(attachment_tool, storage_posts, monkeypatch):
    """The API answers the record as it stood before the upload was confirmed."""
    tool, _, _ = attachment_tool
    _serves_png(monkeypatch)

    result = tool(
        action="upload_from_url", project_id=PROJECT, workitem_id=WORK_ITEM, url="https://example.com/diagram.png"
    )

    assert result["is_uploaded"] is True


# --- reading from file storage ---------------------------------------------------


def test_read_does_not_follow_a_redirect_from_storage(attachment_tool, monkeypatch):
    """The request goes where Plane pointed and nowhere else."""
    tool, _, stub = attachment_tool
    stub("diagram.png", "image/png")
    seen: dict = {}

    def get(url, **kwargs):
        seen.update(kwargs)
        return _Response(b"", {"Location": "http://169.254.169.254/latest/meta-data/"}, status_code=302)

    monkeypatch.setattr(requests, "get", get)

    with pytest.raises(ValueError, match="redirect, which is not followed"):
        tool(action="read", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)
    assert seen["allow_redirects"] is False


def test_a_storage_failure_names_neither_the_url_nor_its_host(attachment_tool, monkeypatch, caplog):
    """The URL is a signed link, and the host is often an internal one."""
    tool, _, stub = attachment_tool
    stub("diagram.png", "image/png")

    def refuse(url, **kwargs):
        raise requests.ConnectionError(
            "HTTPConnectionPool(host='plane-minio', port=9000): refused /uploads/a?X-Amz-Signature=s3cret"
        )

    monkeypatch.setattr(requests, "get", refuse)

    with pytest.raises(ValueError) as raised:
        tool(action="read", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)

    assert "could not be reached" in str(raised.value)
    assert "plane-minio" not in str(raised.value) and "s3cret" not in str(raised.value)
    (warning,) = [record for record in caplog.records if record.levelname == "WARNING"]
    assert warning.args == ("storage.invalid", "ConnectionError"), "the operator still needs to see where it failed"
    assert "s3cret" not in caplog.text, "the rest of a signed address is a credential"


def test_a_storage_read_stops_at_the_deadline(attachment_tool, monkeypatch):
    """A server that trickles bytes cannot hold a worker thread for as long as it likes."""
    from plane_mcp import attachments

    tool, _, stub = attachment_tool
    stub("notes.md", "text/markdown", b"x" * (3 * 64 * 1024))
    clock = iter([0.0, 1.0, attachments.FETCH_DEADLINE_SECONDS + 1.0, attachments.FETCH_DEADLINE_SECONDS + 2.0])
    monkeypatch.setattr(attachments.time, "monotonic", lambda: next(clock))

    with pytest.raises(ValueError, match="took longer than"):
        tool(action="read", project_id=PROJECT, workitem_id=WORK_ITEM, attachment_id=ATTACHMENT)


# --- fetching a caller's URL ----------------------------------------------------


def test_a_url_fetch_stops_at_the_deadline(monkeypatch):
    from plane_mcp import attachments

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo_resolves_publicly)
    body = io.BytesIO(b"x" * (4 * 64 * 1024))
    monkeypatch.setattr(
        urllib3.HTTPSConnectionPool,
        "urlopen",
        lambda self, method, url, *a, **k: SimpleNamespace(
            status=200, headers={}, read1=body.read1, release_conn=lambda: None
        ),
    )
    start = [0.0]

    def clock():
        start[0] += 50.0
        return start[0]

    monkeypatch.setattr(attachments.time, "monotonic", clock)

    with pytest.raises(ValueError, match="took longer than"):
        attachments.fetch_validated_get("https://example.com/slow.bin")


def test_only_so_many_url_fetches_run_at_once(monkeypatch):
    """They run on the server's worker threads; a caller must not be able to hold them all."""
    from plane_mcp import attachments

    monkeypatch.setattr(attachments, "_url_fetch_slots", attachments.threading.BoundedSemaphore(1))
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo_resolves_publicly)

    def second_fetch_while_the_first_is_open(self, method, url, *a, **k):
        with pytest.raises(ValueError, match="Too many URL downloads"):
            attachments.fetch_validated_get("https://example.com/b.png")
        return SimpleNamespace(status=200, headers={}, read1=io.BytesIO(PNG).read1, release_conn=lambda: None)

    monkeypatch.setattr(urllib3.HTTPSConnectionPool, "urlopen", second_fetch_while_the_first_is_open)

    assert attachments.fetch_validated_get("https://example.com/a.png").content == PNG
    # The slot came back: a fetch after the first one is let in.
    monkeypatch.setattr(
        urllib3.HTTPSConnectionPool,
        "urlopen",
        lambda self, method, url, *a, **k: SimpleNamespace(
            status=200, headers={}, read1=io.BytesIO(PNG).read1, release_conn=lambda: None
        ),
    )
    assert attachments.fetch_validated_get("https://example.com/c.png").content == PNG


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_redirect_from_storage_is_not_followed_and_the_upload_is_not_confirmed(
    status, attachment_tool, storage_posts, monkeypatch
):
    """Followed, a 302 or 303 turns the POST into a GET, and the page it lands on answers 200."""
    tool, spy, _ = attachment_tool
    _serves_png(monkeypatch)
    seen: list[dict] = []

    def redirect(url, **kwargs):
        seen.append(kwargs)
        response = requests.Response()
        response.status_code = status
        response.headers["Location"] = "https://storage.example.com/welcome"
        return response

    monkeypatch.setattr(requests, "post", redirect)

    with pytest.raises(ValueError, match=f"answered the upload with a redirect \\(HTTP {status}\\)"):
        tool(action="upload_from_url", project_id=PROJECT, workitem_id=WORK_ITEM, url="https://example.com/d.png")

    assert seen[0]["allow_redirects"] is False
    assert spy.sent == [f"POST {ATTACHMENTS}"], "the record must not be marked as uploaded"
