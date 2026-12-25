# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Authenticated workspace user endpoints: plans and payment orders."""

# Third party imports
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

# Module imports
from plane.billing.api.permissions import PLAN_CHANGE_REFUSED, can_change_workspace_plan
from plane.billing.api.serializers import (
    PaymentOrderCreateSerializer,
    PublicPlanSerializer,
    UserPaymentTransactionSerializer,
)
from plane.billing.models import BillingCycle, PaymentTransaction, Plan, Subscription
from plane.billing.services import terms as term_service
from plane.billing.services.payment import BillingError, create_payment_order
from plane.ai import sales as ai_sales
from plane.billing.services.upgrade import RenewalLockedError, quote_for_workspace
from plane.db.models import Workspace, WorkspaceMember
from plane.license.api.views.base import BaseAPIView

WORKSPACE_NOT_FOUND = "ورک‌اسپیس یافت نشد."
WORKSPACE_MEMBERSHIP_REQUIRED = "برای خرید پلن این ورک‌اسپیس باید عضو فعال آن باشید."
RENEWAL_LOCKED = "تمدید این پلن هنوز باز نشده است."


class PlanListEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = Plan.objects.filter(is_active=True).order_by("sort_order", "code")
        return Response(
            {
                "results": PublicPlanSerializer(queryset, many=True).data,
                "total_results": queryset.count(),
            },
            status=status.HTTP_200_OK,
        )


def read_quote_choice(request, code: str):
    """The plan, term and seats a quote asks for, or the answer that refuses them."""
    plan = Plan.objects.filter(code=code, is_active=True).first()
    if plan is None:
        return refused("The requested plan is not available.", status.HTTP_404_NOT_FOUND)

    # a year is bought as the 12 month term
    if request.query_params.get("cycle", BillingCycle.MONTHLY) != BillingCycle.MONTHLY:
        return refused("Invalid billing cycle.")

    try:
        months = int(request.query_params.get("months", 1))
    except (TypeError, ValueError):
        return refused("Invalid number of months.")
    if months not in term_service.offered_months(plan):
        return refused(f"This plan is not sold for {months} month(s) at once.")

    try:
        seats = int(request.query_params.get("seats", max(plan.min_seats, plan.included_seats)))
    except (TypeError, ValueError):
        return refused("Invalid seat count.")

    if seats < plan.min_seats:
        return refused(f"The plan requires at least {plan.min_seats} seat(s).")
    if seats > plan.max_seats:
        return refused(f"The plan allows at most {plan.max_seats} seat(s).")
    return plan, months, seats, None


def refused(message: str, status_code: int = status.HTTP_400_BAD_REQUEST):
    return None, None, None, Response({"error": message}, status=status_code)


def quote_payload(plan, months: int, seats: int, quote) -> dict:
    cycle = BillingCycle.MONTHLY
    extra_seats = max(0, seats - plan.included_seats)
    percent = term_service.discount_for(months)
    gross = plan.gross_subtotal(seats, cycle, months)
    return {
        "plan_code": plan.code,
        "plan_name": plan.name,
        "cycle": cycle,
        "seats": seats,
        "included_seats": plan.included_seats,
        "extra_seats": extra_seats,
        "min_seats": plan.min_seats,
        "max_seats": plan.max_seats,
        # the lines of the whole term: the seat price is for one month
        "months": months,
        "discount_percent": percent,
        "gross_total_toman": gross,
        "term_discount_toman": gross - plan.calculate_subtotal(seats, cycle, months, percent),
        "base_price_toman": plan.price_for(cycle) * months,
        "per_seat_price_toman": plan.seat_price(cycle),
        "extra_seats_total_toman": plan.seat_price(cycle) * extra_seats * months,
        # what is being bought: a period, or only seats for the time left
        "purchase_kind": quote.kind,
        "added_seats": quote.added_seats,
        "seat_topup_toman": quote.seat_topup_toman,
        "subtotal_toman": quote.full_price_toman,
        "total_toman": quote.payable_toman,
        "credit_applied_toman": quote.credit_applied_toman,
        "new_ends_at": quote.new_ends_at.isoformat() if quote.new_ends_at else None,
        # set when the purchase waits for the paid period to end
        "starts_at": quote.starts_at.isoformat() if quote.starts_at else None,
        "keeps_end_date": quote.keeps_end_date,
        "currency": plan.currency,
    }


class PlanQuoteEndpoint(BaseAPIView):
    """Server side pricing of a plan for a seat count and a billing cycle.

    The web checkout renders a live total, and that total must not be a browser
    side guess: the same Plan.calculate_subtotal() that prices the invoice is
    used here, so the displayed amount and the charged amount cannot diverge.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, code: str):
        plan, months, seats, refusal = read_quote_choice(request, code)
        if refusal is not None:
            return refusal

        # With a workspace the payable amount accounts for what is left of its current
        # period; without one the quote is the plain catalogue price, as before.
        workspace = None
        workspace_slug = (request.query_params.get("workspace_slug") or "").strip()
        if workspace_slug:
            workspace = Workspace.objects.filter(slug=workspace_slug).first()
            if workspace is None:
                return Response({"error": WORKSPACE_NOT_FOUND}, status=status.HTTP_404_NOT_FOUND)
            if not WorkspaceMember.objects.filter(workspace=workspace, member=request.user, is_active=True).exists():
                return Response({"error": WORKSPACE_MEMBERSHIP_REQUIRED}, status=status.HTTP_403_FORBIDDEN)
        try:
            quote = quote_for_workspace(
                workspace=workspace, plan=plan, seats=seats, cycle=BillingCycle.MONTHLY, months=months
            )
        except RenewalLockedError as exc:
            return Response(
                {
                    "error": RENEWAL_LOCKED,
                    "code": "renewal_locked",
                    "lock_days": exc.lock_days,
                    "days_left": exc.days_left,
                },
                status=status.HTTP_409_CONFLICT,
            )

        return Response(quote_payload(plan, months, seats, quote), status=status.HTTP_200_OK)


class PaymentOrderCreateEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PaymentOrderCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        data = serializer.validated_data
        workspace_slug = (data.get("workspace_slug") or "").strip()
        if workspace_slug:
            # paying replaces the workspace's plan, so it takes a live member of that
            # same workspace who is allowed to change it
            workspace = Workspace.objects.filter(slug=workspace_slug).first()
            if workspace is None:
                return Response({"error": WORKSPACE_NOT_FOUND}, status=status.HTTP_404_NOT_FOUND)
            is_active_member = WorkspaceMember.objects.filter(
                workspace=workspace, member=request.user, is_active=True
            ).exists()
            if not is_active_member:
                return Response(
                    {"error": WORKSPACE_MEMBERSHIP_REQUIRED},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if not can_change_workspace_plan(request.user, workspace):
                return Response({"error": PLAN_CHANGE_REFUSED}, status=status.HTTP_403_FORBIDDEN)
        closed = ai_sales.plan_rejection(workspace if workspace_slug else None, data["plan_code"])
        if closed:
            return Response({"error": closed, "code": "ai_sales_closed"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            result = create_payment_order(
                user=request.user,
                plan_code=data["plan_code"],
                seats=data["seats"],
                cycle=data["cycle"],
                months=data["months"],
                mobile=data.get("mobile") or "",
                workspace_slug=workspace_slug,
            )
        except BillingError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "invoice_number": result["invoice"].number,
                "invoice_status": result["invoice"].status,
                "transaction_id": str(result["transaction"].id),
                "gateway_code": result["transaction"].gateway_code,
                "amount_toman": result["transaction"].amount_toman,
                "redirect_url": result["redirect_url"],
                "result_url": f"/billing/result/{result['transaction'].id}/",
            },
            status=status.HTTP_201_CREATED,
        )


class PaymentOrderStatusEndpoint(BaseAPIView):
    """Owner scoped status of one order, polled by the in app result screen.

    PayPing and Digipay confirm asynchronously, so the browser that comes back
    from the gateway cannot read the final outcome from the redirect itself and
    has to ask again until the backend verification task settles the row.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        transaction = PaymentTransaction.objects.filter(pk=pk, user=request.user).select_related("invoice").first()
        if transaction is None:
            return Response({"error": "Order not found"}, status=status.HTTP_404_NOT_FOUND)
        return Response(UserPaymentTransactionSerializer(transaction).data, status=status.HTTP_200_OK)


class SubscriptionListEndpoint(BaseAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = Subscription.objects.filter(user=request.user).select_related("plan")
        from plane.billing.api.serializers import SubscriptionSerializer

        return Response(
            {"results": SubscriptionSerializer(queryset, many=True).data, "total_results": queryset.count()},
            status=status.HTTP_200_OK,
        )
