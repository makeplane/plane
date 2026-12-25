# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from .instance import InstanceEndpoint, SignUpScreenVisitedEndpoint


from .configuration import (
    EmailCredentialCheckEndpoint,
    NotificationChannelCredentialCheckEndpoint,
    InstanceConfigurationEndpoint,
    DisableEmailFeatureEndpoint,
)


from .admin import (
    InstanceAdminEndpoint,
    InstanceAdminSignInEndpoint,
    InstanceAdminSignUpEndpoint,
    InstanceAdminUserMeEndpoint,
    InstanceAdminSignOutEndpoint,
    InstanceAdminUserSessionEndpoint,
)


from .workspace import (
    InstanceWorkSpaceAvailabilityCheckEndpoint,
    InstanceWorkSpaceEndpoint,
)


from .ai_provider import (
    AIModelDetailEndpoint,
    AIModelEndpoint,
    AIModelTestEndpoint,
    AIProviderDetailEndpoint,
    AIProviderEndpoint,
)


from .ai_worker import (
    AIJobEndpoint,
    AIWorkerDetailEndpoint,
    AIWorkerEndpoint,
    AIWorkerTestEndpoint,
)


from .workflow_rule import (
    WorkflowRuleDetailEndpoint,
    WorkflowRuleEndpoint,
    WorkflowRunEndpoint,
)

from .ai_quota import (
    AIQuotaEndpoint,
    AITokenPackDetailEndpoint,
    AITokenPackEndpoint,
    AIWorkspaceQuotaEndpoint,
)

from .ai_skill import AISkillDetailEndpoint, AISkillEndpoint
