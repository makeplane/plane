# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Upgrade pricing and the renewal lock window.

``quote_upgrade`` is pure arithmetic over values the caller has already read:
it touches neither the database nor the clock, so the money rules can be pinned
without a fixture stack. ``quote_for_workspace`` is the one place that reads a
workspace's live subscription, so the quote endpoint, the order endpoint and the
gateway callback all price a purchase the same way.
"""

# Python imports
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

# Module imports
from django.utils import timezone

from plane.billing.models import PRORATION_NO_EXTENSION, BillingCycle, Subscription, SubscriptionStatus

# Amounts shown to the customer are whole thousands of toman, so an invoice reads cleanly.
ROUNDING_STEP_TOMAN = 1000

# What a purchase does to the paid period.
PURCHASE_NEW = "new"
PURCHASE_RENEWAL = "renewal"
PURCHASE_SEAT_ADDON = "seat_addon"
PURCHASE_PLAN_CHANGE = "plan_change"


class RenewalLockedError(Exception):
    """A renewal of the same plan was asked for inside its lock window."""

    def __init__(self, lock_days: int, days_left: int):
        self.lock_days = lock_days
        self.days_left = days_left
        super().__init__(f"Renewal is locked: {days_left} day(s) left, the lock starts at {lock_days} day(s).")


@dataclass(frozen=True)
class CurrentPeriod:
    """The paid period a workspace is in right now."""

    ends_at: datetime
    cycle_length: timedelta
    charge_toman: int
    plan_code: str
    tier_rank: int
    seats: int = 1
    # The billing cycle that was bought; ``cycle_length`` can be longer after a renewal.
    cycle: str = BillingCycle.MONTHLY


@dataclass(frozen=True)
class UpgradeQuote:
    full_price_toman: int
    credit_applied_toman: int
    payable_toman: int
    # None means the current end date is kept (no extension).
    new_ends_at: Optional[datetime]
    kind: str = PURCHASE_NEW
    # Set when the price holds seats added to the running period.
    added_seats: int = 0
    seat_topup_toman: int = 0
    from_seats: int = 0


def _round_to_step(value: Decimal) -> int:
    step = Decimal(ROUNDING_STEP_TOMAN)
    return int((value / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * step)


def unused_value(now: datetime, current: CurrentPeriod) -> Decimal:
    """What is left of the money paid for the running period."""
    remaining_seconds = max(0.0, (current.ends_at - now).total_seconds())
    cycle_seconds = Decimal(str(current.cycle_length.total_seconds()))
    ratio = min(Decimal("1"), Decimal(str(remaining_seconds)) / cycle_seconds)
    return Decimal(int(current.charge_toman)) * ratio


def quote_upgrade(
    *,
    now: datetime,
    current: Optional[CurrentPeriod],
    target_plan_code: str,
    target_tier_rank: int,
    target_full_price_toman: int,
    target_cycle_length: timedelta,
    target_renew_lock_days: int,
    proration_mode: str,
    target_added_seats: int = 0,
    added_seat_price_toman: int = 0,
) -> UpgradeQuote:
    """Quote what a purchase costs and when the paid period ends.

    A purchase is an upgrade only when the target's ``tier_rank`` is strictly
    above the current plan's. Equal ranks are sideways moves and get no credit.

    ``added_seat_price_toman`` is what the added seats of the running plan cost
    for one whole current cycle; they are charged for the time that is left.
    """
    full = int(target_full_price_toman)
    if current is None or current.ends_at <= now:
        # Nothing is paid for right now, so there is nothing to credit or lock.
        return UpgradeQuote(
            full_price_toman=full,
            credit_applied_toman=0,
            payable_toman=full,
            new_ends_at=now + target_cycle_length,
        )

    if target_plan_code == current.plan_code:
        topup = _time_left_price(now, current, added_seat_price_toman)
        if topup and target_cycle_length == cycle_length(current.cycle):
            # More seats on the running period: only they are paid for and no date moves,
            # so the renewal lock has nothing to guard.
            return UpgradeQuote(
                full_price_toman=topup,
                credit_applied_toman=0,
                payable_toman=topup,
                new_ends_at=current.ends_at,
                kind=PURCHASE_SEAT_ADDON,
                added_seats=target_added_seats,
                seat_topup_toman=topup,
                from_seats=current.seats,
            )
        days_left = (current.ends_at - now).days
        if days_left <= target_renew_lock_days:
            raise RenewalLockedError(target_renew_lock_days, days_left)
        # A renewal buys one more period after the paid one, whatever the proration mode.
        # Moving to another cycle with more seats also pays for them until the new period starts.
        return UpgradeQuote(
            full_price_toman=full + topup,
            credit_applied_toman=0,
            payable_toman=full + topup,
            new_ends_at=current.ends_at + target_cycle_length,
            kind=PURCHASE_RENEWAL,
            added_seats=target_added_seats if topup else 0,
            seat_topup_toman=topup,
        )

    # Only a real upgrade is credited, and only when the plan allows proration.
    # A downgrade or sideways move pays full price and keeps the existing end date.
    is_upgrade = target_tier_rank > current.tier_rank
    if not is_upgrade or proration_mode == PRORATION_NO_EXTENSION:
        return UpgradeQuote(
            full_price_toman=full,
            credit_applied_toman=0,
            payable_toman=full,
            new_ends_at=None,
            kind=PURCHASE_PLAN_CHANGE,
        )

    payable = max(0, _round_to_step(Decimal(full) - unused_value(now, current)))
    return UpgradeQuote(
        full_price_toman=full,
        credit_applied_toman=full - payable,
        payable_toman=payable,
        new_ends_at=now + target_cycle_length,
        kind=PURCHASE_PLAN_CHANGE,
    )


def _time_left_price(now: datetime, current: CurrentPeriod, price_per_cycle: int) -> int:
    """A per-cycle price applied to all the paid time that is left, however many cycles it spans."""
    if price_per_cycle <= 0:
        return 0
    remaining = Decimal(str((current.ends_at - now).total_seconds()))
    share = remaining / Decimal(str(cycle_length(current.cycle).total_seconds()))
    # A few minutes left would round to nothing, and a gateway cannot charge zero.
    return max(ROUNDING_STEP_TOMAN, _round_to_step(Decimal(price_per_cycle) * share))


def cycle_length(cycle: str) -> timedelta:
    return timedelta(days=365 if cycle == BillingCycle.YEARLY else 31)


def current_period(workspace, now: datetime) -> Optional[tuple]:
    """The paid period a workspace is in, with the plan's proration mode."""
    subscription = (
        Subscription.objects.filter(workspace=workspace, status=SubscriptionStatus.ACTIVE, ends_at__gt=now)
        .select_related("plan", "source_transaction")
        .order_by("-ends_at")
        .first()
    )
    if subscription is None:
        return None
    return period_of(subscription), subscription.plan.proration_mode


def period_of(subscription: Subscription) -> CurrentPeriod:
    """The running period of a subscription and what was paid for it.

    A renewal stretches the period over the time that was still unused, so the
    transaction records that time and its value (see ``carry_over``).
    """
    transaction = subscription.source_transaction
    meta = (transaction.meta or {}) if transaction is not None else {}
    charge = int(transaction.amount_toman) if transaction is not None else 0
    return CurrentPeriod(
        ends_at=subscription.ends_at,
        cycle_length=cycle_length(subscription.cycle) + timedelta(seconds=int(meta.get("carried_seconds", 0))),
        charge_toman=charge + int(meta.get("carried_value_toman", 0)),
        plan_code=subscription.plan.code,
        tier_rank=subscription.plan.tier_rank,
        seats=subscription.seats,
        cycle=subscription.cycle,
    )


def carry_over(now: datetime, subscription: Subscription) -> dict:
    """The unused part of a running subscription, to be stored on the transaction that adds to it."""
    current = period_of(subscription)
    return {
        "carried_seconds": int((current.ends_at - now).total_seconds()),
        "carried_value_toman": int(unused_value(now, current).to_integral_value(rounding=ROUND_HALF_UP)),
    }


def quote_for_workspace(*, workspace, plan, seats: int, cycle: str, now: Optional[datetime] = None) -> UpgradeQuote:
    """Quote buying ``plan`` for ``workspace``; raises ``RenewalLockedError`` inside the lock window."""
    now = now or timezone.now()
    found = current_period(workspace, now) if workspace is not None else None
    current, proration_mode = found if found is not None else (None, PRORATION_NO_EXTENSION)
    added_seats, added_price = 0, 0
    if current is not None and current.plan_code == plan.code:
        added_seats = max(0, seats - current.seats)
        added_price = plan.extra_seats_cost(seats, current.cycle) - plan.extra_seats_cost(current.seats, current.cycle)
    return quote_upgrade(
        now=now,
        current=current,
        target_plan_code=plan.code,
        target_tier_rank=plan.tier_rank,
        target_full_price_toman=int(plan.calculate_subtotal(seats, cycle)),
        target_cycle_length=cycle_length(cycle),
        target_renew_lock_days=plan.renew_lock_days,
        proration_mode=proration_mode,
        target_added_seats=added_seats,
        added_seat_price_toman=added_price,
    )
