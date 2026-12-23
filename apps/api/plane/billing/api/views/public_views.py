# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Plans and prices for visitors. Read only, and nothing about any workspace or user."""

# Third party imports
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

# Module imports
from plane.billing.api.serializers import PublicPlanSerializer
from plane.billing.api.views.user_views import quote_payload, read_quote_choice
from plane.billing.models import BillingCycle, Plan
from plane.billing.services.public_pricing import comparison_rows, page_enabled
from plane.billing.services.upgrade import quote_for_workspace
from plane.license.api.views.base import BaseAPIView

PAGE_UNAVAILABLE = {"error": "صفحهٔ قیمت‌ها در دسترس نیست."}


class PublicPricingThrottle(AnonRateThrottle):
    # its own budget: a visitor stepping through seat counts must not use up the
    # limit that protects the sign-in endpoints
    scope = "public_pricing"
    rate = "60/minute"


class PublicPricingBaseView(BaseAPIView):
    permission_classes = [AllowAny]
    throttle_classes = [PublicPricingThrottle]
    workspace_access_exempt = True


class PublicPricingEndpoint(PublicPricingBaseView):
    def get(self, request):
        if not page_enabled():
            return Response(PAGE_UNAVAILABLE, status=status.HTTP_404_NOT_FOUND)
        plans = list(Plan.objects.filter(is_active=True).order_by("sort_order", "code"))
        return Response(
            {"plans": PublicPlanSerializer(plans, many=True).data, "comparison": comparison_rows(plans)},
            status=status.HTTP_200_OK,
        )


class PublicPricingQuoteEndpoint(PublicPricingBaseView):
    def get(self, request, code: str):
        if not page_enabled():
            return Response(PAGE_UNAVAILABLE, status=status.HTTP_404_NOT_FOUND)
        plan, months, seats, refusal = read_quote_choice(request, code)
        if refusal is not None:
            return refusal
        # no workspace, whatever the query says: this is the catalogue price
        quote = quote_for_workspace(workspace=None, plan=plan, seats=seats, cycle=BillingCycle.MONTHLY, months=months)
        return Response(quote_payload(plan, months, seats, quote), status=status.HTTP_200_OK)
