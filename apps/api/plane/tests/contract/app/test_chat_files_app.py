# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Files in chat: what may be sent, and who may read it."""

import io
import uuid
import zipfile
from unittest.mock import patch

import pytest
from botocore.exceptions import EndpointConnectionError
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status

from .chat_fixtures import chat_url, direct, make_chat_project, make_member, of_kind  # noqa: F401

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


def _remote_template():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "x")
        archive.writestr("word/document.xml", "x")
        archive.writestr(
            "word/_rels/settings.xml.rels",
            '<Relationship Type="http://x/attachedTemplate" Target="http://evil/a.dotm" TargetMode="External"/>',
        )
    return buffer.getvalue()


def _zip(*names):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in names:
            archive.writestr(name, "x")
    return buffer.getvalue()


@pytest.fixture
def storage():
    with patch("plane.utils.chat.files.S3Storage") as cls:
        cls.return_value.upload_file.return_value = True
        cls.return_value.generate_presigned_url.return_value = "https://files.example/signed"
        cls.return_value.cls = cls
        yield cls.return_value


@pytest.fixture
def chat(session_client, workspace, make_member):  # noqa: F811
    other, other_client = make_member("sara")
    conversation = direct(session_client, workspace, other).data
    return conversation["id"], other_client


def upload(client, workspace, conversation_id, name, content, content_type="application/octet-stream"):
    return client.post(
        chat_url(workspace, "conversations", conversation_id, "files"),
        {"file": SimpleUploadedFile(name, content, content_type=content_type)},
        format="multipart",
    )


def send(client, workspace, conversation_id, body_html="<p></p>", files=()):
    return client.post(
        chat_url(workspace, "conversations", conversation_id, "messages"),
        {"body_html": body_html, "client_id": str(uuid.uuid4()), "attachment_ids": list(files)},
        format="json",
    )


def file_url(workspace, conversation_id, file_id):
    return chat_url(workspace, "conversations", conversation_id, "files", file_id)


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize(
    "name,content,content_type",
    [
        ("shot.png", PNG, "image/png"),
        ("Photo.JPG", b"\xff\xd8\xff\xe0" + b"0" * 16, "image/jpeg"),
        ("doc.pdf", b"%PDF-1.7\n", "application/pdf"),
        (
            "plan.docx",
            _zip("[Content_Types].xml", "word/document.xml"),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        ("data.csv", "نام,تعداد\n".encode(), "text/csv"),
        ("bundle.zip", _zip("a.txt", "img/b.png"), "application/zip"),
    ],
)
def test_an_allowed_file_is_stored_under_our_own_type(
    session_client, workspace, chat, storage, name, content, content_type
):
    response = upload(session_client, workspace, chat[0], name, content, "text/html")

    assert response.status_code == status.HTTP_201_CREATED, response.data
    assert response.data["content_type"] == content_type
    assert response.data["size"] == len(content)
    assert storage.upload_file.call_args.kwargs["content_type"] == content_type
    assert name not in storage.upload_file.call_args.kwargs["object_name"]


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize(
    "name,content",
    [
        ("tool.exe", b"MZ" + b"0" * 16),
        ("run.ps1", b"Remove-Item x"),
        ("page.html", b"<script>alert(1)</script>"),
        ("logo.svg", b"<svg onload='x()'/>"),
        ("noextension", b"hello"),
        ("fake.png", b"MZ" + b"0" * 16),
        ("photo.png.exe", PNG),
        ("binary.txt", b"MZ\x00\x01"),
        ("macro.docx", _zip("[Content_Types].xml", "word/document.xml", "word/vbaProject.bin")),
        ("renamed.docx", _zip("a.txt")),
        ("trojan.zip", _zip("readme.txt", "setup.EXE")),
        ("nested.zip", _zip("inner.zip")),
        ("broken.zip", b"PK\x03\x04garbage"),
        ("empty.txt", b""),
        ("help.zip", _zip("invoice.chm")),
        ("old-office.zip", _zip("invoice.xls")),
        ("shortcut.zip", _zip("readme.txt", "open.library-ms")),
        ("prefixed.zip", b"MZ" + _zip("a.txt")),
        ("ole.docx", _zip("[Content_Types].xml", "word/document.xml", "word/embeddings/oleObject1.bin")),
        ("activex.docx", _zip("[Content_Types].xml", "word/document.xml", "word/activeX/activeX1.xml")),
        ("program.docx", _zip("[Content_Types].xml", "word/document.xml", "word/evil.exe")),
        ("template.docx", _remote_template()),
    ],
)
def test_a_dangerous_or_disguised_file_is_refused(session_client, workspace, chat, storage, name, content):
    response = upload(session_client, workspace, chat[0], name, content)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    storage.upload_file.assert_not_called()


@pytest.mark.contract
@pytest.mark.django_db
def test_a_file_over_the_size_limit_is_refused(session_client, workspace, chat, storage, settings):
    settings.FILE_SIZE_LIMIT = 10

    response = upload(session_client, workspace, chat[0], "a.txt", b"0" * 11)

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
@pytest.mark.django_db
def test_direction_override_characters_are_removed_from_the_name(session_client, workspace, chat, storage):
    response = upload(session_client, workspace, chat[0], "a\u202efdp.txt", b"hello")

    assert response.data["name"] == "afdp.txt"


@pytest.mark.contract
@pytest.mark.django_db
def test_a_file_alone_is_a_message_and_members_can_download_it(session_client, workspace, chat, storage):
    conversation_id, other_client = chat
    file_id = upload(session_client, workspace, conversation_id, "shot.png", PNG).data["id"]

    sent = send(session_client, workspace, conversation_id, files=[file_id])

    assert sent.status_code == status.HTTP_201_CREATED, sent.data
    assert [row["name"] for row in sent.data["attachments"]] == ["shot.png"]
    listed = other_client.get(chat_url(workspace, "conversations", conversation_id, "messages"))
    assert listed.data["results"][0]["attachments"][0]["id"] == file_id
    download = other_client.get(file_url(workspace, conversation_id, file_id))
    assert download.status_code == status.HTTP_302_FOUND
    assert storage.generate_presigned_url.call_args.kwargs["disposition"] == "attachment"
    notice = other_client.get(chat_url(workspace, "notifications")).data[0]
    assert notice["preview"] == "shot.png"


@pytest.mark.contract
@pytest.mark.django_db
def test_an_outsider_can_neither_send_nor_read_files(session_client, workspace, chat, storage, make_member):  # noqa: F811
    conversation_id, _ = chat
    file_id = upload(session_client, workspace, conversation_id, "shot.png", PNG).data["id"]
    send(session_client, workspace, conversation_id, files=[file_id])
    _, outsider = make_member("nima")

    assert upload(outsider, workspace, conversation_id, "a.txt", b"x").status_code == status.HTTP_404_NOT_FOUND
    assert outsider.get(file_url(workspace, conversation_id, file_id)).status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.contract
@pytest.mark.django_db
def test_only_your_own_unsent_file_of_this_chat_can_be_attached(session_client, workspace, chat, storage):
    conversation_id, other_client = chat
    theirs = upload(other_client, workspace, conversation_id, "a.txt", b"x").data["id"]
    elsewhere = of_kind(session_client, workspace, "workspace")[0]["id"]
    from_elsewhere = upload(session_client, workspace, elsewhere, "b.txt", b"x").data["id"]

    for file_id in (theirs, from_elsewhere, str(uuid.uuid4())):
        response = send(session_client, workspace, conversation_id, files=[file_id])
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert session_client.get(file_url(workspace, conversation_id, theirs)).status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.contract
@pytest.mark.django_db
def test_deleting_the_message_deletes_its_file(session_client, workspace, chat, storage):
    conversation_id, other_client = chat
    file_id = upload(session_client, workspace, conversation_id, "a.txt", b"x").data["id"]
    message = send(session_client, workspace, conversation_id, files=[file_id]).data

    session_client.delete(chat_url(workspace, "conversations", conversation_id, "messages", message["id"]))

    assert other_client.get(file_url(workspace, conversation_id, file_id)).status_code == status.HTTP_404_NOT_FOUND
    storage.delete_files.assert_called_once()


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize(
    "name,content",
    [
        ("folders.zip", _zip("img/", "img/a.png", ".DS_Store")),
        ("chart.docx", _zip("[Content_Types].xml", "word/document.xml", "word/embeddings/Sheet.xlsx")),
        ("print.xlsx", _zip("[Content_Types].xml", "xl/workbook.xml", "xl/printerSettings/printerSettings1.bin")),
    ],
)
def test_ordinary_archives_and_office_files_are_accepted(session_client, workspace, chat, storage, name, content):
    response = upload(session_client, workspace, chat[0], name, content)

    assert response.status_code == status.HTTP_201_CREATED, response.data


@pytest.mark.contract
@pytest.mark.django_db
def test_the_api_reaches_storage_by_its_own_address(session_client, workspace, chat, storage):
    conversation_id = chat[0]
    file_id = upload(session_client, workspace, conversation_id, "a.txt", b"x").data["id"]
    message = send(session_client, workspace, conversation_id, files=[file_id]).data
    session_client.delete(chat_url(workspace, "conversations", conversation_id, "messages", message["id"]))

    # the public host of the request is only for links given to the browser
    assert [call.kwargs for call in storage.cls.call_args_list] == [{}, {}]


@pytest.mark.contract
@pytest.mark.django_db
def test_an_unreachable_storage_refuses_the_upload(session_client, workspace, chat, storage):
    storage.upload_file.side_effect = EndpointConnectionError(endpoint_url="http://x")

    response = upload(session_client, workspace, chat[0], "a.txt", b"x")

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
@pytest.mark.django_db
def test_a_message_is_deleted_even_when_storage_cannot_be_reached(session_client, workspace, chat, storage):
    conversation_id = chat[0]
    file_id = upload(session_client, workspace, conversation_id, "a.txt", b"x").data["id"]
    message = send(session_client, workspace, conversation_id, files=[file_id]).data
    storage.delete_files.side_effect = EndpointConnectionError(endpoint_url="http://x")

    response = session_client.delete(chat_url(workspace, "conversations", conversation_id, "messages", message["id"]))

    assert response.status_code == status.HTTP_204_NO_CONTENT


@pytest.mark.contract
@pytest.mark.django_db
def test_a_message_cannot_load_a_picture_from_elsewhere(session_client, workspace, chat):
    body = '<p>hi<img src="https://tracker.example/x.png"></p><image-component src="y"></image-component>'

    response = send(session_client, workspace, chat[0], body_html=body)

    assert response.status_code == status.HTTP_201_CREATED, response.data
    assert "tracker.example" not in response.data["body_html"]
    assert "image-component" not in response.data["body_html"]
