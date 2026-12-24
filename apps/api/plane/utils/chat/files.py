# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Which files may be sent in chat, and where they are kept.

An allow list by extension, and the content has to be what the extension says.
Nothing that runs (programs, scripts, installers), nothing a browser would
execute (HTML, SVG) and no office file with macros. The type we store is ours;
the one the sender claims is ignored.
"""

# Python imports
import io
import unicodedata
import uuid
import zipfile

# Django imports
from django.conf import settings

# Third party imports
from rest_framework import serializers

# Module imports
from plane.settings.storage import S3Storage
from plane.utils.path_validator import sanitize_filename

MAX_FILES_PER_MESSAGE = 5
MAX_ARCHIVE_ENTRIES = 1000
MAX_NAME_LENGTH = 200

_OFFICE = "application/vnd.openxmlformats-officedocument."

# entries that make a zip unsafe to hand to someone; archives inside could hide them
DANGEROUS_IN_ARCHIVE = frozenset(
    "exe dll com scr pif msi msp bat cmd ps1 psm1 vbs vbe js jse mjs cjs wsf wsh hta cpl reg lnk url "
    "jar class apk app dmg pkg deb rpm sh bash zsh py rb pl php asp aspx jsp html htm xhtml svg swf "
    "iso img vhd docm xlsm pptm dotm xltm zip rar 7z gz tgz tar bz2 xz".split()
)


def _extension(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def _starts(*signatures):
    return lambda content: content.startswith(signatures)


def _webp(content):
    return content[:4] == b"RIFF" and content[8:12] == b"WEBP"


def _plain_text(content):
    if b"\x00" in content:
        return False
    try:
        content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False
    return True


def _entries(content):
    """The files inside a zip, or None when it cannot be checked."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
    except (zipfile.BadZipFile, NotImplementedError, ValueError):
        return None
    # an encrypted entry cannot be looked into
    if len(entries) > MAX_ARCHIVE_ENTRIES or any(entry.flag_bits & 0x1 for entry in entries):
        return None
    return [entry.filename.lower().rstrip(". ") for entry in entries]


def _office(folder):
    def check(content):
        names = _entries(content)
        if names is None or "[content_types].xml" not in names:
            return False
        has_macros = any(name.endswith("vbaproject.bin") for name in names)
        return not has_macros and any(name.startswith(folder) for name in names)

    return check


def _safe_zip(content):
    names = _entries(content)
    return names is not None and not any(_extension(name) in DANGEROUS_IN_ARCHIVE for name in names)


ALLOWED = {
    "png": ("image/png", _starts(b"\x89PNG\r\n\x1a\n")),
    "jpg": ("image/jpeg", _starts(b"\xff\xd8\xff")),
    "jpeg": ("image/jpeg", _starts(b"\xff\xd8\xff")),
    "gif": ("image/gif", _starts(b"GIF87a", b"GIF89a")),
    "webp": ("image/webp", _webp),
    "pdf": ("application/pdf", _starts(b"%PDF-")),
    "docx": (_OFFICE + "wordprocessingml.document", _office("word/")),
    "xlsx": (_OFFICE + "spreadsheetml.sheet", _office("xl/")),
    "pptx": (_OFFICE + "presentationml.presentation", _office("ppt/")),
    "txt": ("text/plain", _plain_text),
    "csv": ("text/csv", _plain_text),
    "zip": ("application/zip", _safe_zip),
}


def _refuse(message):
    raise serializers.ValidationError({"file": message})


def check_file(uploaded) -> tuple[str, str, bytes]:
    """(name, content type, content) of an upload, or a ``ValidationError``."""
    if uploaded is None:
        _refuse("Choose a file")
    if uploaded.size > settings.FILE_SIZE_LIMIT:
        _refuse("The file is too large")
    # invisible characters, such as the one that shows "fdp.exe" as "exe.pdf"
    printable = "".join(char for char in uploaded.name or "" if unicodedata.category(char)[0] != "C")
    name = sanitize_filename(printable) or ""
    extension = _extension(name)
    if extension not in ALLOWED:
        _refuse("This type of file cannot be sent")
    content_type, matches = ALLOWED[extension]
    content = uploaded.read()
    if not content or not matches(content):
        _refuse("The file is not what its name says, or it is not safe to send")
    if len(name) > MAX_NAME_LENGTH:
        name = f"{name[: MAX_NAME_LENGTH - len(extension) - 1]}.{extension}"
    return name, content_type, content


def store(request, workspace_id, content, content_type) -> str:
    """Keep the content under a key that says nothing about the file."""
    key = f"{workspace_id}/chat/{uuid.uuid4().hex}"
    uploaded = S3Storage(request=request).upload_file(
        file_obj=io.BytesIO(content), object_name=key, content_type=content_type, extra_args={}
    )
    if not uploaded:
        _refuse("The file could not be saved, try again")
    return key


def download_url(request, attachment) -> str:
    """A short-lived link that always saves the file and never opens it in the app."""
    return S3Storage(request=request).generate_presigned_url(
        object_name=attachment.file_key, disposition="attachment", filename=attachment.name
    )


def remove(request, keys) -> None:
    if keys:
        S3Storage(request=request).delete_files(list(keys))
