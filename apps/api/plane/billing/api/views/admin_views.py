# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""God mode (instance admin) endpoints for gateways, routing, plans and billing records."""

# Django imports

# Third party imports
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.billing.api.views.base import WORKSPACE_NOT_FOUND, WorkspaceContextMixin
from plane.billing.api.serializers import (
    BillingTermsSerializer,
    AdminWorkspaceBillingSerializer,
    BillingAccessLogSerializer,
    FeatureFlagSerializer,
    GatewayRoutingConfigSerializer,
    InvoiceSerializer,
    PaymentGatewayDetailSerializer,
    PaymentTransactionSerializer,
    PlanFeatureFlagSerializer,
    PlanSerializer,
    QueuedTransactionSerializer,
    RenewalNoticeScheduleSerializer,
)
from plane.billing.gateways.registry import supported_codes
from plane.billing.models import (
    BillingAccessLog,
    FeatureFlag,
    GatewayRoutingConfig,
    Invoice,
    LedgerSource,
    PaymentGateway,
    PaymentTransaction,
    Plan,
    PlanFeatureFlag,
    Subscription,
    SubscriptionStatus,
    TransactionStatus,
    live_q,
    started_q,
)
from plane.billing.services import hold as hold_service
from plane.billing.services import ledger as ledger_service
from plane.billing.services import money as money_service
from plane.billing.services import renewal as renewal_service
from plane.billing.services import sms as sms_service
from plane.billing.services import terms as term_service
from plane.billing.services.revenue_trend import TEHRAN, fill_trend, resolve_trend, window
from plane.billing.services.wallet import WalletError
from plane.db.models import NOTIFICATION_CHANNEL_SMS, Workspace, WorkspaceMember
from plane.license.api.permissions import InstanceAdminPermission
from plane.license.api.views.base import BaseAPIView


class BillingAdminAPIView(BaseAPIView):
    """Shared pagination helper for the billing god mode endpoints."""

    permission_classes = [InstanceAdminPermission]

    def paginated(self, request, queryset, serializer, **kwargs):
        queryset = self.filter_queryset(queryset)
        kwargs.setdefault("default_per_page", 50)
        return self.paginate(
            request,
            queryset=queryset,
            on_results=lambda results: serializer(results, many=True).data,
            **kwargs,
        )


class GatewayListCreateEndpoint(BillingAdminAPIView):
    """List or create payment gateways. Credentials are never returned in clear."""

    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        queryset = PaymentGateway.objects.all().order_by("priority", "code")
        return self.paginated(request, queryset, PaymentGatewayDetailSerializer)

    def post(self, request):
        if request.data.get("code") not in supported_codes():
            return Response(
                {"error": f"code must be one of {supported_codes()}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = PaymentGatewayDetailSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class GatewayDetailEndpoint(BillingAdminAPIView):
    permission_classes = [InstanceAdminPermission]

    def get_object(self, pk):
        return PaymentGateway.objects.filter(pk=pk).first()

    def get(self, request, pk):
        gateway = self.get_object(pk)
        if gateway is None:
            return Response({"error": "Gateway not found"}, status=status.HTTP_404_NOT_FOUND)
        return Response(PaymentGatewayDetailSerializer(gateway).data, status=status.HTTP_200_OK)

    def patch(self, request, pk):
        gateway = self.get_object(pk)
        if gateway is None:
            return Response({"error": "Gateway not found"}, status=status.HTTP_404_NOT_FOUND)
        serializer = PaymentGatewayDetailSerializer(gateway, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        gateway = self.get_object(pk)
        if gateway is None:
            return Response({"error": "Gateway not found"}, status=status.HTTP_404_NOT_FOUND)
        if PaymentTransaction.objects.filter(gateway_code=gateway.code).exists():
            return Response(
                {"error": "Gateways with transactions cannot be deleted, disable them instead."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        gateway.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class GatewayRoutingConfigEndpoint(BillingAdminAPIView):
    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        config = GatewayRoutingConfig.get_solo()
        return Response(GatewayRoutingConfigSerializer(config).data, status=status.HTTP_200_OK)

    def patch(self, request):
        config = GatewayRoutingConfig.get_solo()
        serializer = GatewayRoutingConfigSerializer(config, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)


class BillingTermsEndpoint(BillingAdminAPIView):
    """The discount of each purchase term, one table for every plan."""

    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        return Response(self.payload(), status=status.HTTP_200_OK)

    def patch(self, request):
        serializer = BillingTermsSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            term_service.set_discounts(
                {term["months"]: term["discount_percent"] for term in serializer.validated_data["terms"]}
            )
        return Response(self.payload(), status=status.HTTP_200_OK)

    @staticmethod
    def payload() -> dict:
        discounts = term_service.term_discounts()
        return {
            "terms": [{"months": months, "discount_percent": discounts[months]} for months in term_service.TERM_MONTHS]
        }


class PlanListCreateEndpoint(BillingAdminAPIView):
    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        queryset = Plan.objects.all().order_by("sort_order", "code")
        return self.paginated(request, queryset, PlanSerializer)

    def post(self, request):
        serializer = PlanSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class PlanDetailEndpoint(BillingAdminAPIView):
    permission_classes = [InstanceAdminPermission]

    def get_object(self, pk):
        return Plan.objects.filter(pk=pk).first()

    def get(self, request, pk):
        plan = self.get_object(pk)
        if plan is None:
            return Response({"error": "Plan not found"}, status=status.HTTP_404_NOT_FOUND)
        return Response(PlanSerializer(plan).data, status=status.HTTP_200_OK)

    def patch(self, request, pk):
        plan = self.get_object(pk)
        if plan is None:
            return Response({"error": "Plan not found"}, status=status.HTTP_404_NOT_FOUND)
        serializer = PlanSerializer(plan, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        plan = self.get_object(pk)
        if plan is None:
            return Response({"error": "Plan not found"}, status=status.HTTP_404_NOT_FOUND)
        if plan.invoices.exists():
            plan.is_active = False
            plan.save(update_fields=["is_active", "updated_at"])
            return Response(PlanSerializer(plan).data, status=status.HTTP_200_OK)
        plan.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvoiceListEndpoint(BillingAdminAPIView):
    permission_classes = [InstanceAdminPermission]
    filterset_fields = ["status", "cycle", "plan", "user", "number"]
    search_fields = ["number", "user__email"]

    def get(self, request):
        queryset = Invoice.objects.select_related("plan", "user").all()
        status_filter = request.GET.get("status")
        if status_filter:
            queryset = queryset.filter(status__in=str(status_filter).split(","))
        plan_code = request.GET.get("plan_code")
        if plan_code:
            queryset = queryset.filter(plan__code=plan_code)
        return self.paginated(request, queryset, InvoiceSerializer)


class InvoiceDetailEndpoint(BillingAdminAPIView):
    permission_classes = [InstanceAdminPermission]

    def get(self, request, pk):
        invoice = Invoice.objects.filter(pk=pk).first()
        if invoice is None:
            return Response({"error": "Invoice not found"}, status=status.HTTP_404_NOT_FOUND)
        data = InvoiceSerializer(invoice).data
        data["transactions"] = PaymentTransactionSerializer(invoice.transactions.all(), many=True).data
        return Response(data, status=status.HTTP_200_OK)


class TransactionListEndpoint(BillingAdminAPIView):
    filterset_fields = ["status", "gateway_code", "invoice", "user"]
    search_fields = ["gateway_token", "gateway_ref_id", "invoice__number"]

    def get(self, request):
        queryset = PaymentTransaction.objects.select_related("invoice", "user").all()
        gateway_code = request.GET.get("gateway_code")
        if gateway_code:
            queryset = queryset.filter(gateway_code=gateway_code)
        # the cycle lives on the invoice, a transaction row has no own column
        cycle = request.GET.get("cycle")
        if cycle:
            queryset = queryset.filter(invoice__cycle=cycle)
        return self.paginated(request, queryset, PaymentTransactionSerializer)


class TransactionDetailEndpoint(BillingAdminAPIView):
    permission_classes = [InstanceAdminPermission]

    def get(self, request, pk):
        transaction = PaymentTransaction.objects.filter(pk=pk).first()
        if transaction is None:
            return Response({"error": "Transaction not found"}, status=status.HTTP_404_NOT_FOUND)
        return Response(PaymentTransactionSerializer(transaction).data, status=status.HTTP_200_OK)


class QueuedTransactionListEndpoint(BillingAdminAPIView):
    """The ambiguous payment queue (M5): payments whose money sits in a hold.

    Oldest first, because the oldest hold is the one closest to being released
    automatically and the one a payer has been waiting on longest.
    """

    permission_classes = [InstanceAdminPermission]
    search_fields = ["gateway_token", "gateway_ref_id", "invoice__number"]

    def get(self, request):
        queryset = (
            PaymentTransaction.objects.filter(status=TransactionStatus.HELD)
            .select_related("invoice", "user")
            .order_by("held_at", "id")
        )
        gateway_code = request.GET.get("gateway_code")
        if gateway_code:
            queryset = queryset.filter(gateway_code=gateway_code)
        return self.paginated(request, queryset, QueuedTransactionSerializer)


NOT_HELD = {"error": "این تراکنش در صف پرداخت‌های مبهم نیست."}
DESCRIPTION_REQUIRED = {"error": "توضیح تصمیم الزامی است."}
TRANSACTION_NOT_FOUND = {"error": "Transaction not found"}


class HeldTransactionDecisionEndpoint(BillingAdminAPIView):
    """One admin decision on a queued payment. Subclasses say which.

    The decision itself lives in ``services.hold``; this layer only turns the
    outcome into a status code: 404 for a row that is not there, 409 for one
    that is not in the queue, 400 for a decision with no reason.
    """

    permission_classes = [InstanceAdminPermission]
    requires_description = True

    def decide(self, transaction, description, request):  # pragma: no cover - abstract
        raise NotImplementedError

    def post(self, request, pk):
        transaction = PaymentTransaction.objects.filter(pk=pk).select_related("invoice", "user").first()
        if transaction is None:
            return Response(TRANSACTION_NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        description = str(request.data.get("description") or "").strip()
        if self.requires_description and not description:
            return Response(DESCRIPTION_REQUIRED, status=status.HTTP_400_BAD_REQUEST)
        try:
            self.decide(transaction, description, request)
        except hold_service.NotHeld:
            return Response(NOT_HELD, status=status.HTTP_409_CONFLICT)
        except hold_service.DescriptionRequired:
            return Response(DESCRIPTION_REQUIRED, status=status.HTTP_400_BAD_REQUEST)
        except WalletError as exc:
            return Response({"error": str(exc) or "wallet refused the movement"}, status=status.HTTP_409_CONFLICT)
        transaction.refresh_from_db()
        return Response(PaymentTransactionSerializer(transaction).data, status=status.HTTP_200_OK)


class TransactionReleaseHoldEndpoint(HeldTransactionDecisionEndpoint):
    """Finalise the refund: the held amount becomes the workspace's spendable balance."""

    def decide(self, transaction, description, request):
        hold_service.release_held_payment(transaction, description=description, created_by=request.user)


class TransactionRejectHoldEndpoint(HeldTransactionDecisionEndpoint):
    """Close the hold without crediting the wallet: the payer was never charged."""

    def decide(self, transaction, description, request):
        hold_service.reject_held_payment(transaction, description=description, created_by=request.user)


class TransactionRetryEndpoint(HeldTransactionDecisionEndpoint):
    """Verify the payment once more with a fresh attempt budget."""

    requires_description = False

    def decide(self, transaction, description, request):
        hold_service.retry_held_payment(transaction, created_by=request.user)


class FeatureFlagListCreateEndpoint(BillingAdminAPIView):
    """List the feature flag catalogue or add a new capability."""

    permission_classes = [InstanceAdminPermission]
    search_fields = ["code", "name", "description"]

    def get(self, request):
        queryset = FeatureFlag.objects.all().order_by("category", "code")
        # The panel shows the whole catalogue on one page; it is a short, code-defined list.
        return self.paginated(request, queryset, FeatureFlagSerializer, default_per_page=1000)

    def post(self, request):
        serializer = FeatureFlagSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class FeatureFlagDetailEndpoint(BillingAdminAPIView):
    permission_classes = [InstanceAdminPermission]

    def get_object(self, pk):
        return FeatureFlag.objects.filter(pk=pk).first()

    def get(self, request, pk):
        feature_flag = self.get_object(pk)
        if feature_flag is None:
            return Response({"error": "پرچم قابلیت یافت نشد."}, status=status.HTTP_404_NOT_FOUND)
        data = FeatureFlagSerializer(feature_flag).data
        data["granted_plan_count"] = PlanFeatureFlag.objects.filter(feature_flag=feature_flag, is_enabled=True).count()
        data["enabled_workspace_count"] = feature_flag.workspace_activations.filter(is_enabled=True).count()
        return Response(data, status=status.HTTP_200_OK)

    def patch(self, request, pk):
        feature_flag = self.get_object(pk)
        if feature_flag is None:
            return Response({"error": "پرچم قابلیت یافت نشد."}, status=status.HTTP_404_NOT_FOUND)
        serializer = FeatureFlagSerializer(feature_flag, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        feature_flag = self.get_object(pk)
        if feature_flag is None:
            return Response({"error": "پرچم قابلیت یافت نشد."}, status=status.HTTP_404_NOT_FOUND)
        # Turning the master switch off already invalidates every grant and
        # activation, so a flag that is still in use is retired instead.
        if PlanFeatureFlag.objects.filter(feature_flag=feature_flag).exists():
            feature_flag.is_active = False
            feature_flag.save(update_fields=["is_active", "updated_at"])
            return Response(FeatureFlagSerializer(feature_flag).data, status=status.HTTP_200_OK)
        feature_flag.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlanFeatureFlagEndpoint(BillingAdminAPIView):
    """Attach, detach or edit the feature flags a plan is allowed to unlock.

    Two write shapes, because the two admin screens are not the same screen.
    ``POST`` changes one grant and is what a per-flag toggle needs; ``PATCH``
    saves the whole grant set of the plan form in one request, which is what the
    plan editor actually sends. A per-flag screen posting N times cannot report
    a half-saved plan, but the batch has to: one invalid item refuses the whole
    payload and writes nothing, or the catalogue ends up disagreeing with the
    form the administrator is looking at.

    ``PATCH`` deliberately never writes ``config``. It is free-form data other
    code owns, and the ``POST`` path's habit of defaulting it to ``{}`` on every
    upsert is a known pre-existing bug that this path does not copy.
    """

    permission_classes = [InstanceAdminPermission]

    def get_plan(self, pk):
        return Plan.objects.filter(pk=pk).first()

    def get(self, request, pk):
        plan = self.get_plan(pk)
        if plan is None:
            return Response({"error": "پلن یافت نشد."}, status=status.HTTP_404_NOT_FOUND)
        queryset = PlanFeatureFlag.objects.filter(plan=plan).select_related("feature_flag")
        return self.paginated(request, queryset, PlanFeatureFlagSerializer)

    def post(self, request, pk):
        plan = self.get_plan(pk)
        if plan is None:
            return Response({"error": "پلن یافت نشد."}, status=status.HTTP_404_NOT_FOUND)
        # This endpoint is an upsert, so an existing grant is validated as a
        # partial update: the admin flipping ``is_enabled`` back on must not have
        # to resend the limit. On a genuinely new grant the write is full, and a
        # ``number`` flag then has to arrive with its bound.
        feature_flag_id = request.data.get("feature_flag")
        existing = (
            feature_flag_id is not None
            and PlanFeatureFlag.objects.filter(plan=plan, feature_flag_id=feature_flag_id).exists()
        )
        serializer = PlanFeatureFlagSerializer(data=request.data, partial=existing)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        feature_flag = serializer.validated_data["feature_flag"]
        defaults = {
            "is_enabled": serializer.validated_data.get("is_enabled", True),
            # KNOWN, PRE-EXISTING, NOT FIXED HERE: unlike ``limit_value`` below,
            # an omitted ``config`` is wiped rather than left alone. Out of scope
            # for the limit work; recorded so it reads as known, not overlooked.
            "config": serializer.validated_data.get("config", {}),
        }
        # Only when a limit was actually supplied. ``update_or_create`` ignores
        # keys absent from ``defaults``, so omitting the field means "leave the
        # stored limit alone"; a bare ``get`` here would clear it instead.
        if "limit_value" in serializer.validated_data:
            defaults["limit_value"] = serializer.validated_data["limit_value"]
        # the pair is unique, so re-adding an existing grant flips it back on
        # instead of failing on a duplicate key
        grant, _ = PlanFeatureFlag.objects.update_or_create(
            plan=plan,
            feature_flag=feature_flag,
            defaults=defaults,
        )
        return Response(PlanFeatureFlagSerializer(grant).data, status=status.HTTP_201_CREATED)

    def patch(self, request, pk):
        """Save the plan form's entire grant set. All of it, or none of it."""
        plan = self.get_plan(pk)
        if plan is None:
            return Response({"error": "پلن یافت نشد."}, status=status.HTTP_404_NOT_FOUND)

        raw_grants = request.data.get("grants")
        if not isinstance(raw_grants, list):
            return Response(
                {"grants": ["فهرست grants باید یک آرایه باشد."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        codes = [item.get("feature_flag_code") for item in raw_grants if isinstance(item, dict)]
        flags_by_code = {flag.code: flag for flag in FeatureFlag.objects.filter(code__in=codes)}

        # First pass: validate every item and write nothing. A single bad row
        # must not leave the earlier rows saved -- the form would then show a
        # state the database does not hold.
        errors = {}
        prepared = []
        for index, item in enumerate(raw_grants):
            if not isinstance(item, dict):
                errors[index] = "هر مورد باید یک شیء باشد."
                continue

            code = item.get("feature_flag_code")
            flag = flags_by_code.get(code)
            if flag is None:
                errors[code or index] = {"feature_flag_code": "پرچم قابلیت با این کد یافت نشد."}
                continue

            existing = PlanFeatureFlag.objects.filter(plan=plan, feature_flag=flag).first()
            payload = {"feature_flag": str(flag.pk), "is_enabled": item.get("is_enabled", True)}
            # Only when supplied: an omitted limit means "leave the stored one",
            # and a null in the payload is not the same request as no key at all.
            if "limit_value" in item:
                payload["limit_value"] = item["limit_value"]

            serializer = PlanFeatureFlagSerializer(existing, data=payload, partial=existing is not None)
            if not serializer.is_valid():
                errors[code] = serializer.errors
                continue
            prepared.append((flag, serializer))

        if errors:
            return Response({"grants": errors}, status=status.HTTP_400_BAD_REQUEST)

        saved = []
        with transaction.atomic():
            for flag, serializer in prepared:
                defaults = {"is_enabled": serializer.validated_data.get("is_enabled", True)}
                if "limit_value" in serializer.validated_data:
                    defaults["limit_value"] = serializer.validated_data["limit_value"]
                grant, _ = PlanFeatureFlag.objects.update_or_create(
                    plan=plan,
                    feature_flag=flag,
                    defaults=defaults,
                )
                saved.append(grant)

        # The payload's order, so the screen can re-render rows without sorting
        # them again and a second save of the same form is byte-identical.
        return Response({"grants": PlanFeatureFlagSerializer(saved, many=True).data})

    def delete(self, request, pk):
        plan = self.get_plan(pk)
        if plan is None:
            return Response({"error": "پلن یافت نشد."}, status=status.HTTP_404_NOT_FOUND)
        feature_flag_id = request.GET.get("feature_flag")
        if not feature_flag_id:
            return Response({"error": "شناسهٔ پرچم قابلیت لازم است."}, status=status.HTTP_400_BAD_REQUEST)
        deleted, _ = PlanFeatureFlag.objects.filter(plan=plan, feature_flag_id=feature_flag_id).delete()
        if not deleted:
            return Response({"error": "این پرچم به پلن متصل نیست."}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminAccessLogEndpoint(BillingAdminAPIView):
    """Who read which tenant's money: the accountability side of the audit trail.

    Instance admins only, and that is the point of the table rather than a
    limitation of this view. ``BillingAccessLog`` exists because an operator can
    see any workspace's wallet and ledger; "who looked at me" has no meaning to a
    workspace admin, and exposing it to one would widen the surface the log is
    there to narrow.

    This read writes no row of its own. The log records reads that returned a
    balance or a ledger, and this page returns neither -- if it audited itself,
    the trail would fill with entries about operators reading the trail.
    """

    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        # ``Meta.ordering`` is ``-created_at``, so the newest read comes first
        # without a second order_by here that could disagree with it.
        queryset = BillingAccessLog.objects.select_related("workspace", "viewer").all()

        # A query parameter here narrows an instance-wide list the caller is
        # already entitled to read in full, so it cannot widen what they see the
        # way a forged ``?slug=`` on a workspace-scoped route could. It is a
        # filter, like the invoice status filter, and not a scope.
        workspace_slug = request.GET.get("workspace_slug")
        if workspace_slug:
            queryset = queryset.filter(workspace__slug=workspace_slug)

        # Comma separated like the invoice status filter, so one request can ask
        # for both kinds of money read at once. An unknown value matches nothing
        # rather than failing: a filter typo is an empty screen, not a 500.
        view_filter = request.GET.get("view")
        if view_filter:
            queryset = queryset.filter(view__in=str(view_filter).split(","))

        return self.paginated(request, queryset, BillingAccessLogSerializer)


class AdminWorkspaceListEndpoint(BillingAdminAPIView):
    """Every workspace with the three numbers an operator triages by.

    Reads the plan, the seat count and the wallet balance of every tenant. This
    page is deliberately NOT audited row by row: it exists to decide which
    workspace to open, and one log row per tenant per page view would bury the
    deliberate money reads of the detail page in noise. The detail page is where
    money is actually inspected.

    ``on_results`` receives only the page's rows (``paginator.py:714``), so the
    two lookups below cost one query each for the whole page rather than one per
    row.

    The rows are plain dicts rather than a serializer's output because
    ``paginate`` hands the page to ``on_results`` and serialises whatever comes
    back; a ``ModelSerializer`` for a shape no model has would be dead code.
    """

    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        # ``id`` breaks the tie so the ordering is total: the paginator pages by
        # a cursor, and two workspaces sharing a name would otherwise have no
        # stable order between them.
        queryset = Workspace.objects.order_by("name", "id")

        def build(page):
            workspaces = list(page)
            ids = [workspace.pk for workspace in workspaces]
            if not ids:
                return []

            plan_by_workspace = {
                row["workspace_id"]: row
                # the latest begun period wins the row
                for row in Subscription.objects.filter(
                    started_q(), workspace_id__in=ids, status=SubscriptionStatus.ACTIVE
                )
                .order_by(F("ends_at").asc(nulls_last=True))
                .values("workspace_id", "plan__code", "seats")
            }
            # Read-only by construction: ``wallet_balances`` never creates the
            # ledger account, so paging this list leaves no rows behind it.
            balances = money_service.wallet_balances(ids)

            return [
                {
                    "id": str(workspace.pk),
                    "name": workspace.name,
                    "slug": workspace.slug,
                    "plan_code": (plan_by_workspace.get(workspace.pk) or {}).get("plan__code"),
                    "seats": (plan_by_workspace.get(workspace.pk) or {}).get("seats", 0),
                    # An absent account, not a stored zero balance: the account
                    # simply does not exist yet for this workspace.
                    "balance_toman": balances.get(workspace.pk, 0),
                }
                for workspace in workspaces
            ]

        return self.paginate(request, queryset=queryset, on_results=build, default_per_page=50)


class AdminWorkspaceBillingEndpoint(WorkspaceContextMixin, BillingAdminAPIView):
    """The billing picture of one workspace: plan, subscription, seats and money.

    Returns the wallet balance, so it writes an access-log row exactly as the
    wallet endpoint does. The audit trail has to follow the money, not a
    particular URL.

    The workspace is the one the URL resolved. Nothing in this module reads a
    workspace, a slug or a scope out of the query string, so a forged
    ``?slug=other`` has nowhere to land.
    """

    workspace_access_exempt = True

    permission_classes = [InstanceAdminPermission]

    def get(self, request, slug):
        workspace = self.workspace
        if workspace is None:
            # Before the audit row, never after: a row must name a read that
            # actually happened.
            return Response(WORKSPACE_NOT_FOUND, status=status.HTTP_404_NOT_FOUND)

        ledger_service.record_admin_read(workspace=workspace, view=BillingAccessLog.VIEW_WALLET, request=request)

        subscription = (
            Subscription.objects.filter(started_q(), workspace=workspace, status=SubscriptionStatus.ACTIVE)
            .select_related("plan")
            .order_by(F("ends_at").desc(nulls_first=True))
            .first()
        )
        plan = subscription.plan if subscription else None

        return Response(
            AdminWorkspaceBillingSerializer(
                {
                    "id": workspace.pk,
                    "name": workspace.name,
                    "slug": workspace.slug,
                    "plan_code": plan.code if plan else None,
                    "plan_name": plan.name if plan else None,
                    "seats": subscription.seats if subscription else 0,
                    "balance_toman": money_service.wallet_balance(workspace),
                    "hold_balance_toman": money_service.wallet_hold_balance(workspace),
                    "subscription_status": subscription.status if subscription else None,
                    "starts_at": subscription.starts_at if subscription else None,
                    "ends_at": subscription.ends_at if subscription else None,
                    "renew_lock_days": plan.renew_lock_days if plan else None,
                    "proration_mode": plan.proration_mode if plan else None,
                    "active_members": WorkspaceMember.objects.filter(workspace=workspace, is_active=True).count(),
                }
            ).data
        )


class AdminSmsReportEndpoint(BillingAdminAPIView):
    """What the wallets were charged for SMS, next to what was actually delivered.

    The phase's cost report, and it is deliberately not a list of messages: an
    operator asking "what is SMS costing us" cannot answer that from delivery
    rows alone, because the row that says a message went out does not say whether
    the wallet paid for it, and the row that says the wallet paid does not say
    whether the message arrived. The aggregation itself lives in
    ``sms.workspace_cost_rows``, which owns the arithmetic; this endpoint owns
    the scope, the filter and the audit.

    Audited with one row per workspace whose figures the page returned, under
    ``ledger``, through the service so a future report cannot forget it. The
    triage list next door is deliberately NOT audited row by row -- it exists to
    decide which tenant to open, and opening one writes its own row -- but what
    this page hands over is a ledger figure per tenant that no other screen
    shows in bulk, which is the read the trail is for.
    """

    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        # Only workspaces with something to report: a row per tenant would be a
        # page of zeros for every installation that prices nothing.
        queryset = (
            Workspace.objects.filter(
                Q(notification_channel_logs__channel=NOTIFICATION_CHANNEL_SMS)
                | Q(ledger_entries__source=LedgerSource.SMS_CHARGE)
            )
            .distinct()
            # ``id`` breaks the tie so the cursor has a total order: two
            # workspaces sharing a name would otherwise page unstably.
            .order_by("name", "id")
        )

        # A filter on an instance-wide list the caller is already entitled to
        # read in full, exactly like the access log's workspace filter. It cannot
        # widen anything, because nothing in this module takes a scope from the
        # query string.
        workspace_slug = request.GET.get("workspace_slug")
        if workspace_slug:
            queryset = queryset.filter(slug=workspace_slug)

        def build(page):
            workspaces = list(page)

            for workspace in workspaces:
                ledger_service.record_admin_read(
                    workspace=workspace, view=BillingAccessLog.VIEW_LEDGER, request=request
                )

            return sms_service.workspace_cost_rows(workspaces)

        return self.paginate(request, queryset=queryset, on_results=build, default_per_page=50)


class RenewalNoticeScheduleEndpoint(BillingAdminAPIView):
    """The days before a subscription ends on which workspace admins are reminded (phase 5).

    One schedule for the whole instance. A PATCH replaces the list in one save,
    so two admins cannot each add a day the other one removed.
    """

    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        return Response(RenewalNoticeScheduleSerializer(renewal_service.get_schedule()).data)

    def patch(self, request):
        schedule = renewal_service.get_schedule()
        serializer = RenewalNoticeScheduleSerializer(schedule, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data)


class AdminBillingAnalyticsEndpoint(BillingAdminAPIView):
    """Aggregated financial metrics and charts for the instance admin billing dashboard."""

    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        now = timezone.now()

        # 1. Summary metrics
        paid_transactions = PaymentTransaction.objects.filter(status=TransactionStatus.PAID)
        total_revenue_toman = paid_transactions.aggregate(total=Sum("amount_toman"))["total"] or 0
        total_transactions_count = PaymentTransaction.objects.count()
        paid_transactions_count = paid_transactions.count()
        success_rate = (
            round((paid_transactions_count / total_transactions_count * 100), 1)
            if total_transactions_count > 0
            else 0.0
        )

        # MRR from active subscriptions
        # a queued period earns nothing yet, and the one it replaces earns nothing any more
        active_subscriptions = Subscription.objects.filter(live_q(), status=SubscriptionStatus.ACTIVE).select_related(
            "plan"
        )
        active_subscriptions_count = active_subscriptions.count()
        mrr_toman = 0
        for sub in active_subscriptions:
            plan = sub.plan
            if not plan:
                continue
            extra_seats = max(0, (sub.seats or 1) - plan.included_seats)
            if sub.cycle == "yearly":
                yearly_amount = plan.yearly_price_toman + (extra_seats * plan.seat_price(sub.cycle))
                mrr_toman += yearly_amount // 12
            else:
                monthly_amount = plan.monthly_price_toman + (extra_seats * plan.per_seat_price_toman)
                mrr_toman += monthly_amount * (100 - sub.term_discount_percent) // 100

        # 2. Revenue over the chosen range, by day or by Persian month
        try:
            trend = resolve_trend(request.GET, now.astimezone(TEHRAN).date())
        except ValueError as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        since, until = window(trend)
        payments = (
            paid_transactions.annotate(at=Coalesce("paid_at", "created_at"))
            .filter(at__gte=since, at__lt=until)
            .values_list("at", "amount_toman")
        )
        monthly_trend = fill_trend(trend, payments)

        # 3. Plan distribution
        plan_distribution = []
        plans = Plan.objects.all().order_by("sort_order", "code")
        colors = ["#3E63DD", "#30A46C", "#E5484D", "#F76808", "#8E4EC6", "#0091FF"]
        for idx, plan in enumerate(plans):
            sub_count = active_subscriptions.filter(plan=plan).count()
            plan_revenue = (
                paid_transactions.filter(invoice__plan=plan).aggregate(total=Sum("amount_toman"))["total"] or 0
            )
            plan_distribution.append(
                {
                    "key": plan.code,
                    "name": plan.name,
                    "count": sub_count,
                    "revenue_toman": plan_revenue,
                    "color": colors[idx % len(colors)],
                }
            )

        # 4. Gateway distribution
        gateway_distribution = []
        gateways = PaymentGateway.objects.all().order_by("priority", "code")
        gw_colors = ["#10B981", "#6366F1", "#F59E0B", "#EC4899", "#8B5CF6"]
        for idx, gw in enumerate(gateways):
            gw_txs = PaymentTransaction.objects.filter(gateway_code=gw.code)
            gw_total = gw_txs.count()
            gw_paid_txs = gw_txs.filter(status=TransactionStatus.PAID)
            gw_paid = gw_paid_txs.count()
            gw_revenue = gw_paid_txs.aggregate(total=Sum("amount_toman"))["total"] or 0
            gateway_distribution.append(
                {
                    "key": gw.code,
                    "name": gw.title or gw.code,
                    "count": gw_total,
                    "paid_count": gw_paid,
                    "revenue_toman": gw_revenue,
                    "color": gw_colors[idx % len(gw_colors)],
                }
            )

        # 5. Status distribution
        status_map = dict(TransactionStatus.choices)
        status_counts = PaymentTransaction.objects.values("status").annotate(count=Count("id")).order_by("-count")
        status_distribution = [
            {
                "status": row["status"],
                "label": status_map.get(row["status"], row["status"]),
                "count": row["count"],
            }
            for row in status_counts
        ]

        return Response(
            {
                "summary": {
                    "total_revenue_toman": total_revenue_toman,
                    "mrr_toman": mrr_toman,
                    "active_subscriptions": active_subscriptions_count,
                    "total_transactions": total_transactions_count,
                    "paid_transactions": paid_transactions_count,
                    "success_rate": success_rate,
                },
                "monthly_trend": monthly_trend,
                "trend_unit": trend.unit,
                "plan_distribution": plan_distribution,
                "gateway_distribution": gateway_distribution,
                "status_distribution": status_distribution,
            }
        )


class WorkflowSettingDefaultsEndpoint(BillingAdminAPIView):
    """The instance default for each workflow automation. A workspace override is set in the workspace API."""

    permission_classes = [InstanceAdminPermission]

    def _item(self, key):
        from plane.utils.workflow_settings import AUTOMATIONS, effective_setting, setting_source

        return {
            "key": key,
            "configurable": AUTOMATIONS[key].configurable,
            "value": effective_setting(None, key),
            "source": setting_source(None, key),
        }

    def get(self, request):
        from plane.utils.workflow_settings import AUTOMATIONS

        return Response([self._item(key) for key in AUTOMATIONS], status=status.HTTP_200_OK)

    def patch(self, request):
        from plane.utils.workflow_settings import AUTOMATIONS, set_instance_default

        key = request.data.get("key")
        if key not in AUTOMATIONS:
            return Response({"error": "unknown workflow setting"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            set_instance_default(key, request.data.get("value"), request.user)
        except ValueError as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self._item(key), status=status.HTTP_200_OK)
