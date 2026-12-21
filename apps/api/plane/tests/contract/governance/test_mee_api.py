from datetime import date
from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import User, WorkspaceMember
from plane.mee.models import Evaluation
from plane.rbac.bootstrap import assign_role
from plane.rbac.models import Permission, Role


def make_member(workspace, role=15):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"staff-{unique}@plane.so", username=f"staff_{unique}", first_name="Staff")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def assign_named_role(workspace, user, role_name, actor):
    role = Role.objects.get(workspace=workspace, name=role_name)
    assign_role(workspace, user, role, actor=actor)


def make_role(workspace, name, keys, base_role=15):
    role = Role.objects.create(workspace=workspace, name=name, base_role=base_role)
    role.permissions.set(Permission.objects.filter(key__in=keys))
    return role


@pytest.mark.contract
@pytest.mark.django_db
class TestMEE:
    def _setup_definitions(self, admin_client, slug, *, unit="number", direction="higher_better"):
        framework = admin_client.post(
            f"/api/workspaces/{slug}/mee/frameworks/",
            {"name": f"Programme {uuid4().hex[:5]}", "description": "Annual programme"},
            format="json",
        )
        assert framework.status_code == status.HTTP_201_CREATED, framework.data
        indicator = admin_client.post(
            f"/api/workspaces/{slug}/mee/indicators/",
            {
                "framework_id": framework.data["id"],
                "code": f"IND-{uuid4().hex[:4]}",
                "name": "Service delivery",
                "unit": unit,
                "direction": direction,
                "weight": "2.00",
            },
            format="json",
        )
        assert indicator.status_code == status.HTTP_201_CREATED, indicator.data
        period = admin_client.post(
            f"/api/workspaces/{slug}/mee/periods/",
            {
                "name": f"Q1 {uuid4().hex[:4]}",
                "cadence": "quarterly",
                "start_date": "2026-01-01",
                "end_date": "2026-03-31",
                "due_date": "2026-04-15",
            },
            format="json",
        )
        assert period.status_code == status.HTTP_201_CREATED, period.data
        return framework.data, indicator.data, period.data

    def test_target_creates_assignments_and_full_evaluation_workflow(self, workspace, create_user):
        slug = workspace.slug
        admin = client_for(create_user)
        framework, indicator, period = self._setup_definitions(admin, slug)
        staff = make_member(workspace)
        assign_named_role(workspace, staff, "Research Assistance", create_user)
        reviewer = make_member(workspace)
        reviewer_role = make_role(workspace, "ME Reviewer", ["mee.view", "mee.review", "mee.report"], base_role=15)
        assign_role(workspace, reviewer, reviewer_role, actor=create_user)

        target_response = admin.post(
            f"/api/workspaces/{slug}/mee/targets/",
            {
                "indicator_id": indicator["id"],
                "period_id": period["id"],
                "target_value": "100",
                "weight": "1",
                "assignee_ids": [str(staff.id)],
            },
            format="json",
        )
        assert target_response.status_code == status.HTTP_201_CREATED, target_response.data
        evaluations = Evaluation.objects.filter(workspace=workspace)
        assert evaluations.count() == 1
        evaluation = evaluations.first()
        assert evaluation.responsible_id == staff.id
        assert evaluation.status == "pending"

        # Staff sees own evaluation.
        staff_client = client_for(staff)
        listing = staff_client.get(f"/api/workspaces/{slug}/mee/evaluations/")
        assert listing.status_code == status.HTTP_200_OK
        assert len(listing.data) == 1

        # Staff cannot manage definitions.
        denied = staff_client.post(
            f"/api/workspaces/{slug}/mee/frameworks/", {"name": "Nope"}, format="json"
        )
        assert denied.status_code == status.HTTP_403_FORBIDDEN

        # Submit actual 80 against target 100 -> 80% achievement.
        submitted = staff_client.post(
            f"/api/workspaces/{slug}/mee/evaluations/{evaluation.id}/submit/",
            {"actual_value": "80", "notes": "Report attached", "evidence_url": "https://example.com/evidence"},
            format="json",
        )
        assert submitted.status_code == status.HTTP_200_OK, submitted.data
        assert submitted.data["status"] == "submitted"
        assert float(submitted.data["achievement_percent"]) == 80.0
        assert float(submitted.data["weighted_score"]) == 80.0

        # Staff cannot review own evaluation (no mee.review).
        self_review = staff_client.post(
            f"/api/workspaces/{slug}/mee/evaluations/{evaluation.id}/review/",
            {"decision": "approve"},
            format="json",
        )
        assert self_review.status_code == status.HTTP_403_FORBIDDEN

        # Reviewer rejects, staff can resubmit, reviewer approves.
        reviewer_client = client_for(reviewer)
        reject = reviewer_client.post(
            f"/api/workspaces/{slug}/mee/evaluations/{evaluation.id}/review/",
            {"decision": "reject", "review_notes": "Add evidence"},
            format="json",
        )
        assert reject.status_code == status.HTTP_200_OK
        assert reject.data["status"] == "rejected"

        resubmit = staff_client.post(
            f"/api/workspaces/{slug}/mee/evaluations/{evaluation.id}/submit/",
            {"actual_value": "90"},
            format="json",
        )
        assert resubmit.status_code == status.HTTP_200_OK
        assert float(resubmit.data["achievement_percent"]) == 90.0

        approve = reviewer_client.post(
            f"/api/workspaces/{slug}/mee/evaluations/{evaluation.id}/review/",
            {"decision": "approve", "review_notes": "Verified"},
            format="json",
        )
        assert approve.status_code == status.HTTP_200_OK
        assert approve.data["status"] == "approved"

        # Approved evaluations are immutable.
        frozen = staff_client.post(
            f"/api/workspaces/{slug}/mee/evaluations/{evaluation.id}/submit/",
            {"actual_value": "100"},
            format="json",
        )
        assert frozen.status_code == status.HTTP_400_BAD_REQUEST

        # Reports summary requires mee.report; reviewer has it and sees aggregates.
        assert staff_client.get(f"/api/workspaces/{slug}/mee/reports/summary/").status_code == status.HTTP_403_FORBIDDEN
        report = reviewer_client.get(f"/api/workspaces/{slug}/mee/reports/summary/?period_id={period['id']}")
        assert report.status_code == status.HTTP_200_OK
        assert report.data["totals"]["total"] == 1
        assert report.data["totals"]["approved"] == 1
        assert report.data["totals"]["avg_achievement"] == 90.0
        assert report.data["per_indicator"][0]["code"] == indicator["code"]
        assert report.data["per_assignee"][0]["responsible_id"] == str(staff.id)

        export = reviewer_client.get(f"/api/workspaces/{slug}/mee/reports/export/?period_id={period['id']}")
        assert export.status_code == status.HTTP_200_OK
        assert export["Content-Type"] == "text/csv"
        content = export.content.decode()
        assert indicator["code"] in content
        assert "70" not in content.splitlines()[0]

    def test_scoring_directions_text_and_closed_period(self, workspace, create_user):
        slug = workspace.slug
        admin = client_for(create_user)
        staff = make_member(workspace)
        assign_named_role(workspace, staff, "Research Assistance", create_user)
        staff_client = client_for(staff)

        _, lower_indicator, period = self._setup_definitions(admin, slug, direction="lower_better")
        lower_target = admin.post(
            f"/api/workspaces/{slug}/mee/targets/",
            {
                "indicator_id": lower_indicator["id"],
                "period_id": period["id"],
                "target_value": "10",
                "assignee_ids": [str(staff.id)],
            },
            format="json",
        )
        assert lower_target.status_code == status.HTTP_201_CREATED, lower_target.data
        lower_eval = Evaluation.objects.get(target_id=lower_target.data["id"], responsible=staff)
        # Lower is better: target 10, actual 5 -> 200%.
        res = staff_client.post(
            f"/api/workspaces/{slug}/mee/evaluations/{lower_eval.id}/submit/",
            {"actual_value": "5"},
            format="json",
        )
        assert res.status_code == status.HTTP_200_OK
        assert float(res.data["achievement_percent"]) == 200.0

        # Text indicator requires exact match.
        _, text_indicator, text_period = self._setup_definitions(admin, slug, unit="text", direction="exact")
        text_target = admin.post(
            f"/api/workspaces/{slug}/mee/targets/",
            {
                "indicator_id": text_indicator["id"],
                "period_id": text_period["id"],
                "target_text": "Compliant",
                "assignee_ids": [str(staff.id)],
            },
            format="json",
        )
        assert text_target.status_code == status.HTTP_201_CREATED, text_target.data
        text_eval = Evaluation.objects.get(target_id=text_target.data["id"], responsible=staff)
        missing = staff_client.post(
            f"/api/workspaces/{slug}/mee/evaluations/{text_eval.id}/submit/", {"actual_text": ""}, format="json"
        )
        assert missing.status_code == status.HTTP_400_BAD_REQUEST
        text_res = staff_client.post(
            f"/api/workspaces/{slug}/mee/evaluations/{text_eval.id}/submit/",
            {"actual_text": "compliant"},
            format="json",
        )
        assert text_res.status_code == status.HTTP_200_OK
        assert float(text_res.data["achievement_percent"]) == 100.0

        # Closed period rejects submissions.
        admin.patch(
            f"/api/workspaces/{slug}/mee/periods/{period['id']}/", {"status": "closed"}, format="json"
        )
        closed_target = admin.post(
            f"/api/workspaces/{slug}/mee/targets/",
            {
                "indicator_id": self._create_indicator(admin, slug),
                "period_id": period["id"],
                "target_value": "50",
                "assignee_ids": [str(staff.id)],
            },
            format="json",
        )
        assert closed_target.status_code == status.HTTP_201_CREATED, closed_target.data
        closed_eval = Evaluation.objects.get(target_id=closed_target.data["id"], responsible=staff)
        closed = staff_client.post(
            f"/api/workspaces/{slug}/mee/evaluations/{closed_eval.id}/submit/",
            {"actual_value": "25"},
            format="json",
        )
        assert closed.status_code == status.HTTP_400_BAD_REQUEST

    def _create_indicator(self, admin_client, slug):
        indicator = admin_client.post(
            f"/api/workspaces/{slug}/mee/indicators/",
            {
                "code": f"IND-{uuid4().hex[:5]}",
                "name": "Extra indicator",
                "unit": "number",
                "direction": "higher_better",
            },
            format="json",
        )
        assert indicator.status_code == status.HTTP_201_CREATED, indicator.data
        return indicator.data["id"]

    def test_role_and_team_assignment_expands_evaluations(self, workspace, create_user):
        slug = workspace.slug
        admin = client_for(create_user)
        _, indicator, period = self._setup_definitions(admin, slug)
        role = make_role(workspace, "Research Assistants", ["tasks.view"], base_role=15)
        staff_a = make_member(workspace)
        staff_b = make_member(workspace)
        assign_role(workspace, staff_a, role, actor=create_user)

        response = admin.post(
            f"/api/workspaces/{slug}/mee/targets/",
            {
                "indicator_id": indicator["id"],
                "period_id": period["id"],
                "target_value": "10",
                "assignee_role_id": str(role.id),
            },
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert set(Evaluation.objects.filter(workspace=workspace).values_list("responsible_id", flat=True)) == {
            staff_a.id
        }

        # Changing assignees to explicit staff_b creates their evaluation and removes stale pending for staff_a.
        update = admin.patch(
            f"/api/workspaces/{slug}/mee/targets/{response.data['id']}/",
            {"assignee_ids": [str(staff_b.id)], "assignee_role_id": None},
            format="json",
        )
        assert update.status_code == status.HTTP_200_OK, update.data
        active = Evaluation.objects.filter(workspace=workspace)
        assert set(active.values_list("responsible_id", flat=True)) == {staff_b.id}

    def test_permissions_and_validation(self, workspace, create_user):
        slug = workspace.slug
        admin = client_for(create_user)
        _, indicator, period = self._setup_definitions(admin, slug)
        member = make_member(workspace)
        assign_named_role(workspace, member, "Research Assistance", create_user)
        member_client = client_for(member)

        assert member_client.post(
            f"/api/workspaces/{slug}/mee/indicators/",
            {"code": "X", "name": "Nope", "unit": "number", "direction": "higher_better"},
            format="json",
        ).status_code == status.HTTP_403_FORBIDDEN

        bad_dates = admin.post(
            f"/api/workspaces/{slug}/mee/periods/",
            {
                "name": f"Bad {uuid4().hex[:4]}",
                "cadence": "monthly",
                "start_date": "2026-03-01",
                "end_date": "2026-02-01",
            },
            format="json",
        )
        assert bad_dates.status_code == status.HTTP_400_BAD_REQUEST

        no_assignee = admin.post(
            f"/api/workspaces/{slug}/mee/targets/",
            {"indicator_id": indicator["id"], "period_id": period["id"], "target_value": "5"},
            format="json",
        )
        assert no_assignee.status_code == status.HTTP_400_BAD_REQUEST

        duplicate = admin.post(
            f"/api/workspaces/{slug}/mee/targets/",
            {
                "indicator_id": indicator["id"],
                "period_id": period["id"],
                "target_value": "5",
                "assignee_ids": [str(member.id)],
            },
            format="json",
        )
        assert duplicate.status_code == status.HTTP_201_CREATED
        duplicate2 = admin.post(
            f"/api/workspaces/{slug}/mee/targets/",
            {
                "indicator_id": indicator["id"],
                "period_id": period["id"],
                "target_value": "5",
                "assignee_ids": [str(member.id)],
            },
            format="json",
        )
        assert duplicate2.status_code == status.HTTP_400_BAD_REQUEST
