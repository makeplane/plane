# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from plane.license.api.views import (
    AIQuotaEndpoint,
    AITokenPackDetailEndpoint,
    AITokenPackEndpoint,
    AIWorkspaceQuotaEndpoint,
    AIJobEndpoint,
    AIModelDetailEndpoint,
    AIModelEndpoint,
    AIModelTestEndpoint,
    AISkillDetailEndpoint,
    AISkillEndpoint,
    AIProviderDetailEndpoint,
    AIProviderEndpoint,
    AIWorkerDetailEndpoint,
    AIWorkerEndpoint,
    AIWorkerTestEndpoint,
    EmailCredentialCheckEndpoint,
    NotificationChannelCredentialCheckEndpoint,
    InstanceAdminEndpoint,
    InstanceAdminSignInEndpoint,
    InstanceAdminSignUpEndpoint,
    InstanceConfigurationEndpoint,
    DisableEmailFeatureEndpoint,
    InstanceEndpoint,
    SignUpScreenVisitedEndpoint,
    InstanceAdminUserMeEndpoint,
    InstanceAdminSignOutEndpoint,
    InstanceAdminUserSessionEndpoint,
    InstanceWorkSpaceAvailabilityCheckEndpoint,
    InstanceWorkSpaceEndpoint,
    WorkflowRuleDetailEndpoint,
    WorkflowRuleEndpoint,
    WorkflowRunEndpoint,
)

# Imported directly so the shared views __init__ stays untouched
from plane.license.api.views.configuration import (
    BaleWebhookRegisterEndpoint,
    BaleWebhookStatusEndpoint,
    BaleWebhookUnregisterEndpoint,
)

urlpatterns = [
    path("", InstanceEndpoint.as_view(), name="instance"),
    path("ai-workers/", AIWorkerEndpoint.as_view(), name="instance-ai-workers"),
    path("ai-workers/<uuid:pk>/", AIWorkerDetailEndpoint.as_view(), name="instance-ai-worker"),
    path("ai-workers/<uuid:pk>/test/", AIWorkerTestEndpoint.as_view(), name="instance-ai-worker-test"),
    path("ai-providers/", AIProviderEndpoint.as_view(), name="instance-ai-providers"),
    path("ai-providers/<uuid:pk>/", AIProviderDetailEndpoint.as_view(), name="instance-ai-provider"),
    path("ai-providers/<uuid:pk>/models/", AIModelEndpoint.as_view(), name="instance-ai-provider-models"),
    path("ai-models/<uuid:pk>/", AIModelDetailEndpoint.as_view(), name="instance-ai-model"),
    path("ai-skills/", AISkillEndpoint.as_view(), name="instance-ai-skills"),
    path("ai-skills/<uuid:pk>/", AISkillDetailEndpoint.as_view(), name="instance-ai-skill"),
    path("ai-models/<uuid:pk>/test/", AIModelTestEndpoint.as_view(), name="instance-ai-model-test"),
    path("ai-quota/", AIQuotaEndpoint.as_view(), name="instance-ai-quota"),
    path("ai-quota/workspaces/<uuid:pk>/", AIWorkspaceQuotaEndpoint.as_view(), name="instance-ai-workspace-quota"),
    path("ai-packs/", AITokenPackEndpoint.as_view(), name="instance-ai-packs"),
    path("ai-packs/<uuid:pk>/", AITokenPackDetailEndpoint.as_view(), name="instance-ai-pack"),
    path("ai-jobs/<uuid:pk>/", AIJobEndpoint.as_view(), name="instance-ai-job"),
    path("admins/", InstanceAdminEndpoint.as_view(), name="instance-admins"),
    path("admins/me/", InstanceAdminUserMeEndpoint.as_view(), name="instance-admins"),
    path(
        "admins/session/",
        InstanceAdminUserSessionEndpoint.as_view(),
        name="instance-admin-session",
    ),
    path(
        "admins/sign-out/",
        InstanceAdminSignOutEndpoint.as_view(),
        name="instance-admins",
    ),
    path("admins/<uuid:pk>/", InstanceAdminEndpoint.as_view(), name="instance-admins"),
    path(
        "configurations/",
        InstanceConfigurationEndpoint.as_view(),
        name="instance-configuration",
    ),
    path(
        "configurations/disable-email-feature/",
        DisableEmailFeatureEndpoint.as_view(),
        name="disable-email-configuration",
    ),
    path(
        "admins/sign-in/",
        InstanceAdminSignInEndpoint.as_view(),
        name="instance-admin-sign-in",
    ),
    path(
        "admins/sign-up/",
        InstanceAdminSignUpEndpoint.as_view(),
        name="instance-admin-sign-in",
    ),
    path(
        "admins/sign-up-screen-visited/",
        SignUpScreenVisitedEndpoint.as_view(),
        name="instance-sign-up",
    ),
    path(
        "email-credentials-check/",
        EmailCredentialCheckEndpoint.as_view(),
        name="email-credential-check",
    ),
    path(
        "notification-channel-credentials-check/",
        NotificationChannelCredentialCheckEndpoint.as_view(),
        name="notification-channel-credential-check",
    ),
    path(
        "bale-webhook/register/",
        BaleWebhookRegisterEndpoint.as_view(),
        name="bale-webhook-register",
    ),
    path(
        "bale-webhook/unregister/",
        BaleWebhookUnregisterEndpoint.as_view(),
        name="bale-webhook-unregister",
    ),
    path(
        "bale-webhook/status/",
        BaleWebhookStatusEndpoint.as_view(),
        name="bale-webhook-status",
    ),
    path(
        "workspace-slug-check/",
        InstanceWorkSpaceAvailabilityCheckEndpoint.as_view(),
        name="instance-workspace-availability",
    ),
    path("workspaces/", InstanceWorkSpaceEndpoint.as_view(), name="instance-workspace"),
    path("workflow-rules/", WorkflowRuleEndpoint.as_view(), name="instance-workflow-rules"),
    path("workflow-rules/runs/", WorkflowRunEndpoint.as_view(), name="instance-workflow-runs"),
    path("workflow-rules/<uuid:pk>/", WorkflowRuleDetailEndpoint.as_view(), name="instance-workflow-rule"),
]
