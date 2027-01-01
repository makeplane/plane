# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Account and invite emails are retried after a temporary mail server error, but not after a refusal."""

import json
import smtplib
from functools import partial
from unittest import mock

import pytest
from django.core import mail
from django.core.cache import cache
from django.core.mail.backends.locmem import EmailBackend

from plane.bgtasks.forgot_password_task import forgot_password
from plane.bgtasks.magic_link_code_task import magic_link
from plane.bgtasks.project_add_user_email_task import project_add_user_email
from plane.bgtasks.project_invitation_task import project_invitation
from plane.bgtasks.user_activation_email_task import user_activation_email
from plane.bgtasks.user_deactivation_email_task import user_deactivation_email
from plane.bgtasks.user_email_update_task import send_email_update_confirmation, send_email_update_magic_code
from plane.bgtasks.workspace_invitation_task import workspace_invitation
from plane.db.models import Project, ProjectMember, ProjectMemberInvite, WorkspaceMemberInvite
from plane.settings.redis import redis_instance
from plane.utils.email import CONNECT_TIMEOUT

SITE = "http://testserver"
INVITEE = "invitee@plane.so"
CODE_LIFETIME = 600
RESET_LINK_LIFETIME = 3600

TASKS = {
    "forgot_password": forgot_password,
    "magic_link": magic_link,
    "project_add_user_email": project_add_user_email,
    "project_invitation": project_invitation,
    "send_email_update_confirmation": send_email_update_confirmation,
    "send_email_update_magic_code": send_email_update_magic_code,
    "user_activation_email": user_activation_email,
    "user_deactivation_email": user_deactivation_email,
    "workspace_invitation": workspace_invitation,
}


@pytest.fixture
def task_args(workspace, create_user):
    project = Project.objects.create(name="Test Project", identifier="TP", workspace=workspace)
    member = ProjectMember.objects.create(project=project, member=create_user, role=15)
    WorkspaceMemberInvite.objects.create(workspace=workspace, email=INVITEE, token="workspace-token", role=15)
    ProjectMemberInvite.objects.create(
        workspace=workspace, project=project, email=INVITEE, token="project-token", role=15
    )
    login_key = f"magic_{create_user.email}"
    redis_instance().set(login_key, json.dumps({"email": create_user.email, "token": "123456"}), ex=60)
    return {
        "forgot_password": ("Test", create_user.email, "uid", "token", SITE),
        "magic_link": (create_user.email, login_key, "123456"),
        "project_add_user_email": (SITE, str(member.id), str(create_user.id)),
        "project_invitation": (INVITEE, str(project.id), "project-token", SITE, create_user.email),
        "send_email_update_confirmation": (create_user.email,),
        "send_email_update_magic_code": (INVITEE, "123456"),
        "user_activation_email": (SITE, str(create_user.id)),
        "user_deactivation_email": (SITE, str(create_user.id)),
        "workspace_invitation": (INVITEE, str(workspace.id), "workspace-token", SITE, create_user.email),
    }


@pytest.fixture
def mail_server():
    """Fails with each error in `side_effect`, one per attempt; None delivers the email."""
    deliver = EmailBackend.send_messages

    with mock.patch.object(EmailBackend, "send_messages", autospec=True) as send:

        def _fail_with(*errors):
            remaining = list(errors)

            def _send(backend, messages):
                error = remaining.pop(0) if len(remaining) > 1 else remaining[0]
                if error:
                    raise error
                return deliver(backend, messages)

            send.side_effect = _send
            return send

        yield _fail_with


@pytest.mark.unit
@pytest.mark.django_db
class TestEmailTaskRetries:
    @pytest.mark.parametrize("name", TASKS)
    def test_email_is_sent_once_the_mail_server_is_back(self, name, task_args, mail_server):
        send = mail_server(ConnectionRefusedError("down"), smtplib.SMTPServerDisconnected("dropped"), None)

        TASKS[name].apply(args=task_args[name])

        assert send.call_count == 3
        assert len(mail.outbox) == 1

    @pytest.mark.parametrize("name", TASKS)
    def test_refused_email_is_not_retried(self, name, task_args, mail_server):
        send = mail_server(smtplib.SMTPRecipientsRefused({INVITEE: (550, b"no such user")}))

        TASKS[name].apply(args=task_args[name])

        assert send.call_count == 1

    @pytest.mark.parametrize("name", TASKS)
    def test_only_the_last_attempt_is_logged_as_an_error(self, name, task_args, mail_server, caplog):
        send = mail_server(ConnectionRefusedError("down"))

        result = TASKS[name].apply(args=task_args[name])

        logged = [(r.name, r.levelname) for r in caplog.records if r.name.startswith("plane.")]
        assert send.call_count == TASKS[name].max_retries + 1
        # Production hides warnings from plane.exception, so the retries go to the worker log
        assert logged == [("plane.worker", "WARNING")] * TASKS[name].max_retries + [("plane.exception", "ERROR")]
        assert result.successful()

    @pytest.mark.parametrize(
        ("name", "lifetime"),
        [
            ("magic_link", CODE_LIFETIME),
            ("send_email_update_magic_code", CODE_LIFETIME),
            ("forgot_password", RESET_LINK_LIFETIME),
        ],
    )
    def test_last_attempt_leaves_time_to_use_the_code_or_link(self, name, lifetime, task_args, mail_server):
        mail_server(ConnectionRefusedError("down"))

        with mock.patch.object(TASKS[name], "retry", wraps=TASKS[name].retry) as retry:
            TASKS[name].apply(args=task_args[name])

        waits = [call.kwargs["countdown"] for call in retry.call_args_list]
        assert len(waits) == TASKS[name].max_retries
        assert sum(waits) <= lifetime * 0.6

    @pytest.mark.parametrize("name", TASKS)
    def test_every_attempt_limits_the_time_to_connect(self, name, task_args):
        timeouts = []

        def _open(backend):
            timeouts.append(backend.timeout)
            raise TimeoutError("timed out")

        with mock.patch.object(EmailBackend, "open", autospec=True, side_effect=_open):
            TASKS[name].apply(args=task_args[name])

        assert timeouts == [CONNECT_TIMEOUT] * (TASKS[name].max_retries + 1)


@pytest.mark.unit
class TestCodeIsCheckedBeforeSending:
    """The code is checked once connected, because connecting can take longer than the code lives."""

    @pytest.fixture(params=["magic_link", "new_address"])
    def code(self, request):
        """Stores "11111111" as the live code; gives the function that changes it and the task call."""
        if request.param == "magic_link":
            key = "magic_email-retries@plane.so"
            save, delete = partial(redis_instance().set, ex=60), redis_instance().delete
            call = (magic_link, ("email-retries@plane.so", key, "11111111"), {})
        else:
            key = "magic_email_update_email-retries"
            save, delete = partial(cache.set, timeout=60), cache.delete
            call = (send_email_update_magic_code, (INVITEE, "11111111"), {"code_key": key})

        def _replace_with(token):
            if token:
                save(key, json.dumps({"email": "email-retries@plane.so", "token": token}))
            else:
                delete(key)

        _replace_with("11111111")
        yield _replace_with, call
        delete(key)

    def test_live_code_is_sent(self, code, db):
        _, (task, args, kwargs) = code

        task.apply(args=args, kwargs=kwargs)

        assert len(mail.outbox) == 1

    @pytest.mark.parametrize("newer_code", [None, "22222222"], ids=["expired", "replaced"])
    def test_dead_code_is_not_sent(self, code, db, newer_code):
        replace_with, (task, args, kwargs) = code

        with mock.patch.object(EmailBackend, "open", side_effect=lambda: replace_with(newer_code)) as connect:
            task.apply(args=args, kwargs=kwargs)

        assert connect.call_count == 1
        assert mail.outbox == []
