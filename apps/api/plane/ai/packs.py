# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Bought token packs: buying one, and taking tokens from those a workspace holds.

The one that ends soonest is spent first."""

# Python imports
from datetime import timedelta

# Django imports
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

# Module imports
from plane.billing.services import wallet
from plane.billing.services.entitlements import feature_gate_rejection, resolve_workspace_plan
from plane.db.models import AIPackDraw, AIPackPurchase, AITokenPack

FLAG = "ai_token_packs"


class PurchaseRefused(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message

    def body(self) -> dict:
        return {"error": self.message, "code": self.code}


def usable(workspace):
    """Packs with tokens left that have not ended, soonest ending first."""
    return (
        AIPackPurchase.objects.filter(workspace=workspace, remaining__gt=0)
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))
        .order_by(F("expires_at").asc(nulls_last=True), "created_at")
    )


def draw(rows, amount: int, usage_id: int) -> None:
    """Takes ``amount`` from the locked rows, which hold at least that much."""
    now = timezone.now()
    left = amount
    for row in rows:
        if not left:
            return
        taken = min(row.remaining, left)
        row.remaining -= taken
        if row.expires_at is None and row.valid_days:
            # a pack that starts at first use starts now
            row.expires_at = now + timedelta(days=row.valid_days)
        row.save(update_fields=["remaining", "expires_at", "updated_at"])
        AIPackDraw.objects.create(usage_id=usage_id, purchase=row, amount=taken)
        left -= taken


@transaction.atomic
def correct(usage_id: int, difference: int) -> None:
    """Gives back what a call did not use, or takes the little more it did."""
    draws = list(AIPackDraw.objects.filter(usage_id=usage_id).select_related("purchase").order_by("-id"))
    if not draws:
        return
    rows = AIPackPurchase.objects.select_for_update().in_bulk([d.purchase_id for d in draws])
    if difference > 0:
        row = rows[draws[0].purchase_id]
        taken = min(row.remaining, difference)
        row.remaining -= taken
        row.save(update_fields=["remaining", "updated_at"])
        draws[0].amount += taken
        draws[0].save(update_fields=["amount"])
        return
    back = -difference
    for item in draws:
        if not back:
            return
        returned = min(item.amount, back)
        row = rows[item.purchase_id]
        row.remaining += returned
        row.save(update_fields=["remaining", "updated_at"])
        item.amount -= returned
        item.save(update_fields=["amount"])
        back -= returned


def on_sale(workspace):
    """The active packs this workspace's plan may buy."""
    plan = resolve_workspace_plan(workspace)
    return (
        AITokenPack.objects.filter(is_active=True)
        .filter(Q(plans__isnull=True) | Q(plans=plan))
        .distinct()
    )


def buy(workspace, pack: AITokenPack, user, request_key: str, before_plan=None) -> AIPackPurchase:
    """Charges the wallet and hands over the pack. The same ``request_key`` buys once."""
    from plane.ai import sales

    done = AIPackPurchase.objects.filter(workspace=workspace, request_key=request_key).first()
    if done:
        return done
    rejection = feature_gate_rejection(workspace, FLAG, message="خرید بستهٔ توکن در پلن شما فعال نیست.")
    if rejection:
        raise PurchaseRefused(rejection["code"], rejection["error"])
    if not on_sale(workspace).filter(pk=pack.pk).exists():
        raise PurchaseRefused("pack_not_on_sale", "این بسته برای پلن شما فروخته نمی‌شود.")
    reason = sales.pack_rejection(pack)
    if reason:
        raise PurchaseRefused("ai_sales_closed", reason)

    try:
        with transaction.atomic():
            # one buyer of this pack at a time, so the monthly limit cannot be passed
            AITokenPack.objects.select_for_update().get(pk=pack.pk)
            if pack.monthly_limit is not None:
                since = timezone.now() - timedelta(days=30)
                bought = AIPackPurchase.objects.filter(workspace=workspace, pack=pack, created_at__gte=since).count()
                if bought >= pack.monthly_limit:
                    raise PurchaseRefused("pack_monthly_limit", "سقف خرید ماهانهٔ این بسته پر شده است.")
            if pack.price_toman:
                wallet.charge_ai_pack(
                    workspace=workspace,
                    amount_toman=pack.price_toman,
                    idempotency_key=f"ai-pack:{workspace.pk}:{request_key}",
                    description=f"بستهٔ توکن «{pack.name}»",
                    created_by=user,
                )
            chooses = pack.consume == "buyer"
            first = bool(before_plan) if chooses else pack.consume == "before_plan"
            ends = None
            if pack.valid_days and pack.starts == "purchase":
                ends = timezone.now() + timedelta(days=pack.valid_days)
            return AIPackPurchase.objects.create(
                workspace=workspace,
                pack=pack,
                bought_by=user,
                request_key=request_key,
                name=pack.name,
                tokens=pack.tokens,
                remaining=pack.tokens,
                price_toman=pack.price_toman,
                before_plan=first,
                buyer_chooses=chooses,
                valid_days=pack.valid_days,
                expires_at=ends,
                windows=pack.windows,
                member_cap_applies=pack.member_cap_applies,
            )
    except wallet.InsufficientBalance as error:
        raise PurchaseRefused("insufficient_balance", "موجودی کیف پول کافی نیست.") from error


def as_dict(row: AIPackPurchase) -> dict:
    return {
        "id": str(row.pk),
        "name": row.name,
        "tokens": row.tokens,
        "remaining": row.remaining,
        "price_toman": row.price_toman,
        "before_plan": row.before_plan,
        "buyer_chooses": row.buyer_chooses,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "valid_days": row.valid_days,
        "bought_at": row.created_at.isoformat(),
    }
