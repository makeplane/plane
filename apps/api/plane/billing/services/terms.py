# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""How many months can be bought at once, and what each term takes off the price.

The list of terms is fixed; the instance admin sets the percentages. A term with no
saved row keeps its starting percentage.
"""

# Module imports
from plane.billing.models import BillingTerm
from plane.billing.services.entitlements import plan_has_feature

FLAG_CODE = "multi_month_billing"

TERM_MONTHS = (1, 2, 3, 6, 9, 12)
DEFAULT_DISCOUNTS = {1: 0, 2: 0, 3: 5, 6: 10, 9: 15, 12: 20}
# a whole discount would leave nothing for a gateway to charge
MAX_DISCOUNT_PERCENT = 90


def term_discounts() -> dict:
    saved = dict(BillingTerm.objects.filter(months__in=TERM_MONTHS).values_list("months", "discount_percent"))
    # one month is the price the others are measured against
    return {**DEFAULT_DISCOUNTS, **saved, 1: 0}


def discount_for(months: int) -> int:
    return term_discounts().get(months, 0)


def offered_months(plan) -> list:
    return list(TERM_MONTHS) if plan_has_feature(plan, FLAG_CODE) else [1]


def terms_for_plan(plan) -> list:
    discounts = term_discounts()
    return [{"months": months, "discount_percent": discounts[months]} for months in offered_months(plan)]


def set_discounts(values: dict) -> None:
    for months, percent in values.items():
        BillingTerm.objects.update_or_create(months=months, defaults={"discount_percent": percent})
