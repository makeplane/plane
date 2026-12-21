"""Minimal dependency-free single-page PDF writer for credential sheets."""


def _escape(text):
    return str(text).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap(text, width=88):
    text = str(text)
    words = text.split(" ")
    lines = []
    current = ""
    for word in words:
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= width:
            current = f"{current} {word}"
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def build_credentials_pdf(*, organization_name, email, temporary_password, expires_at, role_name, access_type, web_url):
    """Return a simple, valid PDF document as bytes."""
    content = []
    y = 790
    title = "Taskika Account Invitation"
    content.append(("bold", 22, 56, y, title))
    y -= 34
    content.append(("regular", 12, 56, y, f"Organization: {organization_name}"))
    y -= 22
    content.append(("bold", 13, 56, y, f"Email: {email}"))
    y -= 22
    content.append(("bold", 13, 56, y, f"Temporary password: {temporary_password}"))
    y -= 22
    content.append(("regular", 12, 56, y, f"Expires at (UTC): {expires_at.strftime('%Y-%m-%d %H:%M UTC')}"))
    y -= 22
    content.append(("regular", 12, 56, y, f"Role: {role_name}"))
    y -= 22
    content.append(("regular", 12, 56, y, f"Access type: {access_type}"))
    y -= 40

    content.append(("bold", 15, 56, y, "Getting started"))
    y -= 26
    instructions = [
        f"1. Open {web_url}",
        "2. Sign in with the email address and temporary password shown above.",
        "3. You will be asked to change your password immediately after signing in.",
        "4. Choose a strong new password. After that, the temporary password cannot be used.",
        "5. Keep this document confidential and delete it after your first sign-in.",
        "",
        "The temporary password expires 24 hours after it was issued. If it has expired,",
        "contact your organization administrator to generate new credentials.",
    ]
    for instruction in instructions:
        for line in _wrap(instruction, 92):
            content.append(("regular", 12, 56, y, line))
            y -= 20

    stream_lines = []
    for font_key, size, x, line_y, text in content:
        font = "F2" if font_key == "bold" else "F1"
        stream_lines.append(f"BT /{font} {size} Tf {x} {line_y} Td ({_escape(text)}) Tj ET")
    stream = "\n".join(stream_lines).encode("latin-1", errors="replace")

    objects = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objects.append(
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>"
    )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
    objects.append(b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream")

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode("ascii"))
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)
