# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What the pricing page may tell a visitor who has not signed in.

A visitor has no workspace and no plan, so the page itself follows the system
default of its flag, and the comparison is worked out per plan on sale with the
same rule a workspace on that plan would get.
"""

# Module imports
from plane.billing.models import LIMIT_TYPE_NUMBER, FeatureFlag, PlanFeatureFlag

FLAG_CODE = "public_pricing"

# tools of the people who build the product, and the page's own switch
# the term selector already shows whether several months can be bought
INTERNAL_FLAG_CODES = (FLAG_CODE, "multi_month_billing", "design_system", "design_system_template")


def page_enabled() -> bool:
    flag = FeatureFlag.objects.filter(code=FLAG_CODE).first()
    return flag is not None and flag.on_by_default


def _value(flag, grant):
    enabled = grant.is_enabled if grant is not None else flag.on_by_default
    limit = None
    if flag.limit_type == LIMIT_TYPE_NUMBER:
        limit = grant.limit_value if grant is not None else None
        # without a number and not open by default, the workspace would be refused
        if limit is None and not flag.on_by_default:
            enabled = False
    return {"enabled": enabled, "limit": limit if enabled else None}


def comparison_rows(plans):
    """One row per feature a visitor may compare, with what each plan grants."""
    grants = {(grant.plan_id, grant.feature_flag_id): grant for grant in PlanFeatureFlag.objects.filter(plan__in=plans)}
    flags = (
        FeatureFlag.objects.filter(is_public=True).exclude(code__in=INTERNAL_FLAG_CODES).order_by("category", "code")
    )
    return [
        {
            "code": flag.code,
            "name": flag.name,
            "description": flag.description,
            "category": flag.category,
            "unit_label": flag.unit_label,
            "values": {plan.code: _value(flag, grants.get((plan.id, flag.id))) for plan in plans},
        }
        for flag in flags
    ]
