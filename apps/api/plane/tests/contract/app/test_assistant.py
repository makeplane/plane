# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The assistant reads and changes only what its user may, and changes only after approval."""

import json
from datetime import timedelta
from importlib import import_module

import pytest
from django.apps import apps
from django.utils import timezone
from rest_framework.test import APIClient

from plane.ai import client, quota
from plane.assistant import agent, service, tools
from plane.assistant.gateway import ToolError
from plane.billing.models import FeatureFlag
from plane.db.models import (
    AIAction,
    AIConversation,
    DomainEvent,
    Issue,
    IssueComment,
    IssueWorklog,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)


@pytest.fixture(autouse=True)
def flag(db):
    """Tests run without migrations; this is what the registering one does."""
    for name in ("0056_register_ai_assistant_flag", "0058_register_ai_assistant_auto_flag"):
        import_module(f"plane.billing.migrations.{name}").register_flag(apps, None)
    return FeatureFlag.objects.get(code="ai_assistant")


def _user(name, workspace=None, role=15):
    user = User.objects.create(email=f"{name}@example.com", username=name, display_name=name)
    if workspace:
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Apollo", identifier="APL", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    State.objects.create(name="Todo", group="unstarted", project=project, color="#000000", default=True)
    State.objects.create(name="Done", group="completed", project=project, color="#000000")
    return project


@pytest.fixture
def item(project, create_user):
    return Issue.objects.create(
        name="Fix the login page",
        project=project,
        state=State.objects.get(project=project, name="Todo"),
        description_html="<p>Users cannot sign in</p>",
    )


@pytest.fixture
def queued(monkeypatch):
    """Turns are queued on commit; a test runs them itself."""
    turns = []
    monkeypatch.setattr(service, "enqueue", lambda conversation: turns.append(str(conversation.pk)))
    monkeypatch.setattr(service, "configured", lambda *args: True)
    return turns


@pytest.fixture
def model(monkeypatch):
    """A scripted model: each call takes the next answer. What it was sent is kept."""

    class Script(list):
        seen = []

    script = Script()
    script.seen = []

    def complete(role, messages, **options):
        script.seen.append({"messages": messages, "tools": [t["function"]["name"] for t in options["tools"]]})
        assert options["workspace"] and options["user"], "every call is counted against a quota"
        answer = script.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return {"choices": [{"message": answer}]}

    monkeypatch.setattr(client, "complete", complete)
    return script


def say(text):
    return {"content": text}


def call(tool, call_id="c1", **arguments):
    return {
        "content": "",
        "tool_calls": [{"id": call_id, "function": {"name": tool, "arguments": json.dumps(arguments)}}],
    }


def base(workspace):
    return f"/api/workspaces/{workspace.slug}/assistant/"


def ask(session, workspace, queued, text="hello", **extra):
    response = session.post(f"{base(workspace)}conversations/", {"message": text, **extra}, format="json")
    assert response.status_code == 201, response.data
    agent.run_turn(response.data["id"])
    return session.get(f"{base(workspace)}conversations/{response.data['id']}/").data


def tool_results(conversation_id):
    rows = AIConversation.objects.get(pk=conversation_id).messages.filter(role="tool")
    return [json.loads(row.content) for row in rows]


def decide(session, workspace, action, decision="approve"):
    return session.post(f"{base(workspace)}actions/{action['id']}/{decision}/")


@pytest.mark.django_db
class TestReading:
    def test_the_model_reads_through_tools_and_answers(self, session_client, workspace, item, queued, model):
        model.extend([call("search_work_items", query="login"), say("Found APL-1.")])
        data = ask(session_client, workspace, queued, "where is the login bug?")
        assert data["state"] == "idle"
        assert data["messages"][-1]["content"] == "Found APL-1."
        assert tool_results(data["id"]) == [[{"key": "APL-1", "title": "Fix the login page", "state": "Todo"}]]

    def test_every_reading_tool_answers(self, create_user, workspace, project, item):
        ctx = tools.context_for(create_user, workspace)
        assert tools.list_projects(ctx, {})[0]["key"] == "APL"
        assert {s["name"] for s in tools.list_states(ctx, {"project": "apl"})} == {"Todo", "Done"}
        assert tools.list_members(ctx, {"project": str(project.id)}) == [create_user.display_name]
        assert tools.search_work_items(ctx, {"query": "login", "project": "APL"})[0]["key"] == "APL-1"
        detail = tools.get_work_item(ctx, {"key": "apl-1"})
        assert detail["description"] == "Users cannot sign in" and detail["state"] == "Todo"
        assert tools.my_timers(ctx, {}) == []
        assert tools.work_item_time(ctx, {"key": "APL-1"})["key"] == "APL-1"
        assert "workspace" in tools.my_ai_usage(ctx, {})

    def test_a_project_key_in_persian(self, create_user, workspace, item):
        Project.objects.filter(pk=item.project_id).update(identifier="تیمآز")
        ctx = tools.context_for(create_user, workspace)
        assert tools.get_work_item(ctx, {"key": "تیمآز-1"})["title"] == item.name
        assert tools.project_keys(create_user, workspace) == ["تیمآز"]
        assert tools.parse_key("تیمآز-۱") == "تیمآز-1"  # Persian digits are read too
        assert tools.parse_key("../x-1") == "" and tools.parse_key("a/b-1") == ""

    def test_my_work_items(self, create_user, workspace, item):
        item.assignees.add(create_user, through_defaults={"project": item.project, "workspace": workspace})
        rows = tools.my_work_items(tools.context_for(create_user, workspace), {})
        assert rows == [{"key": "APL-1", "title": item.name, "state": "Todo", "priority": "none", "due": None}]

    def test_a_member_outside_the_project_reads_nothing_of_it(self, workspace, project, item):
        outsider = _user("outsider", workspace)
        ctx = tools.context_for(outsider, workspace)
        assert tools.list_projects(ctx, {}) == []
        assert tools.search_work_items(ctx, {"query": "login"}) == []
        for run, arguments in (
            (tools.get_work_item, {"key": "APL-1"}),
            (tools.list_states, {"project": "APL"}),
            (tools.list_members, {"project": str(project.id)}),
            (tools.preview_update, {"key": "APL-1", "priority": "high"}),
            (tools.preview_create, {"project": "APL", "name": "x"}),
            (tools.add_comment, {"key": "APL-1", "text": "x"}),
        ):
            with pytest.raises(ToolError):
                run(ctx, arguments)
        assert not IssueComment.objects.exists()

    def test_someone_outside_the_workspace_has_no_tools_and_no_api(self, workspace, queued):
        stranger = _user("stranger")
        with pytest.raises(ToolError):
            tools.context_for(stranger, workspace)
        session = APIClient()
        session.force_authenticate(stranger)
        assert session.get(base(workspace)).status_code == 403
        response = session.post(f"{base(workspace)}conversations/", {"message": "hi"}, format="json")
        assert response.status_code == 403

    def test_a_guest_is_offered_no_editing(self, workspace, queued, model):
        guest = _user("guest", workspace, role=5)
        session = APIClient()
        session.force_authenticate(guest)
        model.extend([call("find_tools", domain="editing"), call("create_work_item", "c2", name="x"), say("no")])
        data = ask(session, workspace, queued)
        offered = set(model.seen[1]["tools"])
        assert "add_comment" in offered and not offered & {"create_work_item", "update_work_item"}
        assert "no tool called" in tool_results(data["id"])[1]["error"]
        assert not AIAction.objects.exists()

    def test_domains_open_on_demand_and_stay_within_the_cap(self, session_client, workspace, queued, model):
        model.extend([call("find_tools", domain="editing"), say("ok")])
        ask(session_client, workspace, queued)
        assert "update_work_item" not in model.seen[0]["tools"] and "update_work_item" in model.seen[1]["tools"]
        everything = list(tools.DOMAINS)
        assert len(tools.opened(everything, 20)) <= tools.MAX_DOMAIN_TOOLS


@pytest.mark.django_db
class TestChanging:
    def _proposal(self, session_client, workspace, queued, model, tool="update_work_item", **arguments):
        arguments = arguments or {"key": "APL-1", "state": "done"}
        model.extend([call("find_tools", domain="editing"), call(tool, "w1", **arguments)])
        data = ask(session_client, workspace, queued, "do it")
        return data

    def test_nothing_changes_until_approved(self, session_client, workspace, item, queued, model):
        data = self._proposal(session_client, workspace, queued, model)
        item.refresh_from_db()
        assert data["state"] == "awaiting" and item.state.name == "Todo"
        [action] = data["actions"]
        assert action["preview"]["changes"] == [{"field": "state", "from": "Todo", "to": "Done"}]
        assert action["preview"]["target"] == "APL-1 · Fix the login page"

        response = decide(session_client, workspace, action)
        assert response.status_code == 200, response.data
        item.refresh_from_db()
        assert item.state.name == "Done" and response.data["actions"][0]["state"] == "done"
        assert DomainEvent.objects.filter(entity_id=item.id, origin="assistant").exists()

        # the model hears the outcome, and the same card cannot run twice
        assert response.data["state"] == "running"
        model.append(say("Done."))
        agent.run_turn(data["id"])
        assert model.seen[-1]["messages"][-1] == {
            "role": "tool",
            "tool_call_id": "w1",
            "content": '{"key": "APL-1", "updated": true}',
        }
        assert decide(session_client, workspace, action).status_code == 409

    def test_rejecting_changes_nothing(self, session_client, workspace, item, queued, model):
        data = self._proposal(session_client, workspace, queued, model)
        assert decide(session_client, workspace, data["actions"][0], "reject").status_code == 200
        item.refresh_from_db()
        assert item.state.name == "Todo" and AIAction.objects.get().state == "rejected"

    def test_an_expired_card_does_not_run(self, session_client, workspace, item, queued, model):
        data = self._proposal(session_client, workspace, queued, model)
        AIAction.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        assert decide(session_client, workspace, data["actions"][0]).status_code == 409
        item.refresh_from_db()
        assert item.state.name == "Todo" and AIAction.objects.get().state == "expired"
        assert AIConversation.objects.get().state == "idle"

    def test_only_the_owner_decides_or_reads(self, session_client, workspace, item, queued, model):
        data = self._proposal(session_client, workspace, queued, model)
        other = APIClient()
        other.force_authenticate(_user("admin2", workspace, role=20))
        assert decide(other, workspace, data["actions"][0]).status_code == 404
        assert other.get(f"{base(workspace)}conversations/{data['id']}/").status_code == 404
        assert other.get(base(workspace)).data["conversations"] == []
        other.delete(f"{base(workspace)}conversations/{data['id']}/")
        assert AIConversation.objects.filter(pk=data["id"]).exists()
        assert session_client.delete(f"{base(workspace)}conversations/{data['id']}/").status_code == 204
        assert not AIConversation.objects.exists()

    def test_permission_is_checked_again_when_approving(
        self, session_client, workspace, create_user, item, queued, model
    ):
        data = self._proposal(session_client, workspace, queued, model)
        ProjectMember.objects.filter(member=create_user).update(is_active=False)
        response = decide(session_client, workspace, data["actions"][0])
        item.refresh_from_db()
        assert response.data["actions"][0]["state"] == "failed" and item.state.name == "Todo"

    def test_writing_instead_of_deciding_means_no(self, session_client, workspace, item, queued, model):
        data = self._proposal(session_client, workspace, queued, model)
        url = f"{base(workspace)}conversations/{data['id']}/messages/"
        assert session_client.post(url, {"message": "never mind"}, format="json").status_code == 200
        model.append(say("Fine."))
        agent.run_turn(data["id"])
        sent = model.seen[-1]["messages"]
        for index, message in enumerate(sent):
            for offset, tool_call in enumerate(message.get("tool_calls") or []):
                assert sent[index + 1 + offset]["tool_call_id"] == tool_call["id"]
        assert AIAction.objects.get().state == "rejected"

    def test_create_comment_and_timer(self, session_client, workspace, project, item, queued, model):
        for name, arguments in (
            ("create_work_item", {"project": "APL", "name": "New page", "description": "a\n<b>", "assignees": ["me"]}),
            ("add_comment", {"key": "APL-1", "text": "Looking at it"}),
        ):
            data = self._proposal(session_client, workspace, queued, model, name, **arguments)
            response = decide(session_client, workspace, data["actions"][0])
            assert response.data["actions"][0]["state"] == "done", response.data["actions"][0]
            model.append(say("ok"))
            agent.run_turn(data["id"])
        created = Issue.objects.get(name="New page")
        assert [str(a.pk) for a in created.assignees.all()] == [str(created.created_by_id)]
        assert created.description_html == "<p>a</p><p>&lt;b&gt;</p>" and created.created_by is not None
        assert IssueComment.objects.get().comment_stripped == "Looking at it"

        for name in ("start_timer", "stop_timer"):
            model.extend([call("find_tools", domain="time"), call(name, "t1", key="APL-1")])
            data = ask(session_client, workspace, queued, name)
            response = decide(session_client, workspace, data["actions"][0])
            assert response.data["actions"][0]["state"] == "done", response.data["actions"][0]
            model.append(say("ok"))
            agent.run_turn(data["id"])
        assert IssueWorklog.objects.get().is_running is False

    def test_a_bad_value_is_told_to_the_model_instead_of_a_card(self, session_client, workspace, item, queued, model):
        model.extend(
            [
                call("find_tools", domain="editing"),
                call("update_work_item", "w1", key="APL-1", priority="asap"),
                say("sorry"),
            ]
        )
        data = ask(session_client, workspace, queued)
        assert data["state"] == "idle" and not data["actions"]
        assert "priority is one of" in tool_results(data["id"])[1]["error"]

    def test_a_wrong_name_is_answered_with_the_right_ones(self, create_user, workspace, item):
        ctx = tools.context_for(create_user, workspace)
        with pytest.raises(ToolError, match="Done"):
            tools.preview_update(ctx, {"key": "APL-1", "state": "Finished"})
        with pytest.raises(ToolError, match="members are"):
            tools.preview_update(ctx, {"key": "APL-1", "assignees": ["nobody"]})


@pytest.mark.django_db
class TestModes:
    def run(self, session_client, workspace, model, queued, mode, *answers):
        model.extend(answers)
        response = session_client.post(
            f"{base(workspace)}conversations/", {"message": "do it", "mode": mode}, format="json"
        )
        assert response.status_code == 201, response.data
        agent.run_turn(queued[-1])
        return session_client.get(f"{base(workspace)}conversations/{response.data['id']}/").data

    def change(self):
        return [
            call("find_tools", domain="editing"),
            call("update_work_item", "c2", key="APL-1", state="done"),
            say("ok"),
        ]

    def test_automatic_runs_at_once_and_shows_the_card(self, session_client, workspace, item, model, queued):
        data = self.run(session_client, workspace, model, queued, "auto", *self.change())
        item.refresh_from_db()
        assert item.state.name == "Done"
        assert data["state"] == "idle" and [a["state"] for a in data["actions"]] == ["done"]

    def test_asking_waits(self, session_client, workspace, item, model, queued):
        data = self.run(session_client, workspace, model, queued, "ask", *self.change()[:2])
        item.refresh_from_db()
        assert item.state.name != "Done" and data["state"] == "awaiting"

    def test_planning_changes_nothing(self, session_client, workspace, item, model, queued):
        data = self.run(session_client, workspace, model, queued, "plan", *self.change())
        item.refresh_from_db()
        assert item.state.name != "Done" and data["actions"] == []
        offered = model.seen[-1]["tools"]
        assert "update_work_item" not in offered

    def test_flag_off_refuses_automatic(self, session_client, workspace, queued):
        FeatureFlag.objects.filter(code="ai_assistant_auto").update(is_active=True)
        response = session_client.get(base(workspace))
        assert response.data["modes"] == ["ask", "plan"]
        body = {"message": "hi", "mode": "auto"}
        assert session_client.post(f"{base(workspace)}conversations/", body, format="json").status_code == 403

    def test_tokens_are_counted(self, session_client, workspace, model, queued, monkeypatch):
        answer = say("hi")
        response = {
            "choices": [{"message": answer}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20},
            "answered_by": {"label": "Fast", "context": 64000},
        }
        monkeypatch.setattr(client, "complete", lambda *args, **options: response)
        data = self.run(session_client, workspace, model, queued, "ask")
        assert data["usage"] == {
            "tokens_in": 100,
            "tokens_out": 20,
            "context_tokens": 120,
            "context_limit": 64000,
            "answered_by": "Fast",
            "compactions": 0,
        }


@pytest.mark.django_db
class TestLimits:
    def test_the_flag_closes_the_assistant(self, session_client, workspace, queued, flag):
        flag.is_active = True  # "active" is how a flag that is off by default is stored
        flag.save()
        assert session_client.get(base(workspace)).data["enabled"] is False
        response = session_client.post(f"{base(workspace)}conversations/", {"message": "hi"}, format="json")
        assert response.status_code == 403

    def test_the_flag_is_registered_and_on(self, workspace):
        assert service.enabled(workspace)

    def test_no_model_no_conversation(self, session_client, workspace, monkeypatch):
        monkeypatch.setattr(service, "configured", lambda *args: False)
        response = session_client.post(f"{base(workspace)}conversations/", {"message": "hi"}, format="json")
        assert response.status_code == 409 and not AIConversation.objects.exists()

    @pytest.mark.parametrize(
        "raised,code",
        [
            (quota.QuotaExceeded("member", "daily", None), "quota"),
            (client.AIBusy("full"), "busy"),
            (client.AIError("HTTP 500"), "model"),
            (RuntimeError("boom"), "internal"),
        ],
    )
    def test_a_failed_turn_says_why(self, session_client, workspace, queued, model, raised, code):
        model.append(raised)
        data = ask(session_client, workspace, queued)
        assert data["state"] == "failed" and data["error"] == code

    def test_a_model_that_never_stops_is_stopped(self, session_client, workspace, queued, model):
        model.extend([call("list_projects", f"c{n}") for n in range(10)])
        data = ask(session_client, workspace, queued)
        assert data["error"] == "too_long" and len(model.seen) == agent.MAX_MODEL_CALLS

    def test_one_answer_at_a_time(self, session_client, workspace, queued, model):
        response = session_client.post(f"{base(workspace)}conversations/", {"message": "hi"}, format="json")
        url = f"{base(workspace)}conversations/{response.data['id']}/messages/"
        assert session_client.post(url, {"message": "again"}, format="json").status_code == 409
        AIConversation.objects.update(turn_started_at=timezone.now() - timedelta(hours=1))
        assert session_client.post(url, {"message": "again"}, format="json").status_code == 200

    def test_what_is_on_screen_is_only_named_to_someone_who_may_see_it(self, workspace, create_user, project):
        conversation = AIConversation.objects.create(
            workspace=workspace, user=create_user, context={"project_id": str(project.id)}
        )
        ctx = tools.context_for(create_user, workspace)
        assert "Apollo" in agent.system_prompt(conversation, ctx)
        outsider = _user("outsider", workspace)
        conversation.user = outsider
        assert "Apollo" not in agent.system_prompt(conversation, tools.context_for(outsider, workspace))
