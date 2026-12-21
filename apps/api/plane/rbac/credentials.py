import secrets
import string
from datetime import timedelta

from django.utils import timezone

from plane.authentication.utils.password import is_password_strong
from plane.rbac.models import MemberCredential

TEMPORARY_PASSWORD_TTL = timedelta(hours=24)


def generate_temporary_password(length=16):
    upper = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    lower = "abcdefghijkmnopqrstuvwxyz"
    digits = "23456789"
    symbols = "!@#$%&*?"
    alphabet = upper + lower + digits + symbols
    while True:
        chars = [
            secrets.choice(upper),
            secrets.choice(upper),
            secrets.choice(lower),
            secrets.choice(lower),
            secrets.choice(digits),
            secrets.choice(digits),
            secrets.choice(symbols),
            secrets.choice(symbols),
        ] + [secrets.choice(alphabet) for _ in range(max(length - 8, 0))]
        secrets.SystemRandom().shuffle(chars)
        password = "".join(chars)
        if is_password_strong(password):
            return password


def issue_member_credential(workspace, user, role=None, actor=None):
    now = timezone.now()
    expires_at = now + TEMPORARY_PASSWORD_TTL
    credential = MemberCredential.objects.create(
        workspace=workspace,
        user=user,
        role=role,
        issued_at=now,
        expires_at=expires_at,
        must_change_password=True,
        created_by=actor,
    )
    return credential


def get_pending_credential(user):
    if user is None or not getattr(user, "pk", None):
        return None
    return (
        MemberCredential.objects.filter(user=user, must_change_password=True)
        .order_by("-created_at")
        .first()
    )


def is_credential_expired(credential, now=None):
    if credential is None:
        return False
    return (now or timezone.now()) >= credential.expires_at


def complete_password_change(user):
    now = timezone.now()
    return MemberCredential.objects.filter(user=user, must_change_password=True).update(
        must_change_password=False,
        password_changed_at=now,
        updated_at=now,
    )
