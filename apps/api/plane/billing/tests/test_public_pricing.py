# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Plans, comparison and price for a visitor who has not signed in."""

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag
from plane.utils.constants import RESTRICTED_WORKSPACE_SLUGS

URL = "/api/billing/public/pricing/"


@pytest.fixture(autouse=True)
def fresh_request_limit():
    cache.clear()


def switch_page(on=True):
    # ``is_active`` False is what "on by default" is stored as
    FeatureFlag.objects.update_or_create(code="public_pricing", defaults={"name": "page", "is_active": not on})


def make_plan(code, **fields):
    values = {
        "name": code,
        "monthly_price_toman": 1000,
        "yearly_price_toman": 0,
        "per_seat_price_toman": 100,
        "included_seats": 0,
        "min_seats": 1,
        "max_seats": 10,
        **fields,
    }
    return Plan.objects.create(code=code, **values)


def make_flag(code, on_by_default=False, **fields):
    flag, _ = FeatureFlag.objects.update_or_create(
        code=code, defaults={"name": code, "is_active": not on_by_default, **fields}
    )
    return flag


def grant(plan, flag, is_enabled=True, limit_value=None):
    PlanFeatureFlag.objects.update_or_create(
        plan=plan, feature_flag=flag, defaults={"is_enabled": is_enabled, "limit_value": limit_value}
    )


def rows(response):
    return {row["code"]: row["values"] for row in response.json()["comparison"]}


@pytest.mark.unit
@pytest.mark.django_db
class TestPublicPricing:
    def test_a_visitor_sees_the_plans_on_sale_and_nothing_internal(self):
        switch_page()
        make_plan("pro", sort_order=2)
        make_plan("basic", sort_order=1)
        make_plan("old", is_active=False)

        response = APIClient().get(URL)

        assert response.status_code == 200
        plans = response.json()["plans"]
        assert [plan["code"] for plan in plans] == ["basic", "pro"]
        assert not {"id", "sms_prices", "renew_lock_days"} & set(plans[0])

    def test_the_comparison_says_what_each_plan_really_grants(self):
        switch_page()
        basic, pro = make_plan("basic"), make_plan("pro")
        everyone = make_flag("everyone", on_by_default=True)
        paid = make_flag("paid")
        counted = make_flag("counted", limit_type="number", unit_label="پروژه")
        grant(basic, everyone, is_enabled=False)
        grant(pro, paid)
        grant(pro, counted, limit_value=5)
        # a number feature granted without a number is refused at run time
        grant(basic, counted)
        make_flag("hidden", on_by_default=True, is_public=False)
        make_flag("design_system", on_by_default=True)

        comparison = rows(APIClient().get(URL))

        off = {"enabled": False, "limit": None}
        on = {"enabled": True, "limit": None}
        assert comparison["everyone"] == {"basic": off, "pro": on}
        assert comparison["paid"] == {"basic": off, "pro": on}
        assert comparison["counted"] == {"basic": off, "pro": {"enabled": True, "limit": 5}}
        assert not {"hidden", "design_system", "public_pricing"} & set(comparison)

    def test_the_price_is_the_catalogue_price_and_no_workspace_changes_it(self):
        switch_page()
        make_plan("pro")

        response = APIClient().get(f"{URL}pro/quote/?seats=3&cycle=monthly&workspace_slug=someone-elses")

        assert response.status_code == 200
        assert response.json()["total_toman"] == 1300
        assert response.json()["credit_applied_toman"] == 0

    @pytest.mark.parametrize(
        "query,status_code",
        [("seats=11", 400), ("seats=0", 400), ("seats=x", 400), ("seats=1&cycle=yearly", 400)],
    )
    def test_a_choice_the_plan_does_not_sell_is_refused(self, query, status_code):
        switch_page()
        make_plan("pro")

        assert APIClient().get(f"{URL}pro/quote/?{query}").status_code == status_code

    def test_a_plan_off_sale_has_no_price(self):
        switch_page()
        make_plan("old", is_active=False)

        assert APIClient().get(f"{URL}old/quote/?seats=1").status_code == 404

    @pytest.mark.parametrize("registered", [True, False])
    def test_switched_off_it_gives_nothing_away(self, registered):
        if registered:
            switch_page(on=False)
        else:
            FeatureFlag.objects.filter(code="public_pricing").delete()
        make_plan("pro")

        for url in (URL, f"{URL}pro/quote/?seats=1"):
            response = APIClient().get(url)
            assert response.status_code == 404
            assert "plans" not in response.json() and "total_toman" not in response.json()

    def test_the_signed_in_catalogue_stays_closed(self):
        switch_page()
        make_plan("pro")

        assert APIClient().get("/api/billing/plans/").status_code in (401, 403)

    def test_no_workspace_can_take_the_page_address(self):
        assert "pricing" in RESTRICTED_WORKSPACE_SLUGS
