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
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

# Django imports
from django.db.models import Max
from django.utils import timezone

# Module imports

from plane.billing.models import (
    PRORATION_NO_EXTENSION,
    BillingCycle,
    Subscription,
    SubscriptionStatus,
    started_q,
    term_discount_toman,
)
from plane.billing.services import terms as term_service

# Amounts shown to the customer are whole thousands of toman, so an invoice reads cleanly.
ROUNDING_STEP_TOMAN = 1000

# What a purchase does to the paid period.
PURCHASE_NEW = "new"
PURCHASE_RENEWAL = "renewal"
PURCHASE_SEAT_ADDON = "seat_addon"
PURCHASE_PLAN_CHANGE = "plan_change"
# A cheaper or equal plan, or fewer seats: it begins when what is already paid for ends.
PURCHASE_SCHEDULED_CHANGE = "scheduled_change"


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
    # How many months that cycle spans, and the discount it was bought with.
    months: int = 1
    discount_percent: int = 0


@dataclass(frozen=True)
class UpgradeQuote:
    full_price_toman: int
    credit_applied_toman: int
    payable_toman: int
    # When the paid period ends after this purchase.
    new_ends_at: Optional[datetime]
    kind: str = PURCHASE_NEW
    # When a queued purchase begins; None means it takes effect at once.
    starts_at: Optional[datetime] = None
    # The running period changes plan and keeps its end date.
    keeps_end_date: bool = False
    # Set when the order must be billed on another cycle than the one asked for.
    cycle: Optional[str] = None
    # Set when the price holds seats added to the running period.
    added_seats: int = 0
    seat_topup_toman: int = 0
    from_seats: int = 0
    # The term the order is billed for and the discount in its price.
    months: int = 1
    discount_percent: int = 0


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
    target_seats: Optional[int] = None,
    paid_until: Optional[datetime] = None,
    target_current_cycle_price_toman: Optional[int] = None,
) -> UpgradeQuote:
    """Quote what a purchase costs and when the paid period ends.

    A purchase is an upgrade only when the target's ``tier_rank`` is strictly
    above the current plan's. A lower or equal rank, or fewer seats on the same
    plan, is paid in full and queued after ``paid_until``, the end of everything
    already paid for.

    ``added_seat_price_toman`` is what the added seats of the running plan cost
    for one whole current cycle; they are charged for the time that is left.
    ``target_current_cycle_price_toman`` prices the target for one current cycle,
    for an upgrade that keeps the end date.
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

    def queued() -> UpgradeQuote:
        starts_at = max(current.ends_at, paid_until or current.ends_at)
        return UpgradeQuote(
            full_price_toman=full,
            credit_applied_toman=0,
            payable_toman=full,
            new_ends_at=starts_at + target_cycle_length,
            kind=PURCHASE_SCHEDULED_CHANGE,
            starts_at=starts_at,
        )

    if target_plan_code == current.plan_code:
        topup = _time_left_price(now, current, added_seat_price_toman)
        if topup and target_cycle_length == cycle_length(current.cycle, current.months):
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
        if target_seats is not None and target_seats < current.seats:
            return queued()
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

    if target_tier_rank <= current.tier_rank:
        return queued()

    if proration_mode == PRORATION_NO_EXTENSION:
        # Only the difference for the days that are left, and no date moves.
        price = full if target_current_cycle_price_toman is None else target_current_cycle_price_toman
        rest = _time_left_price(now, current, price)
        unused = _round_to_step(unused_value(now, current))
        payable = max(min(ROUNDING_STEP_TOMAN, rest), rest - unused)
        return UpgradeQuote(
            full_price_toman=rest,
            credit_applied_toman=rest - payable,
            payable_toman=payable,
            new_ends_at=current.ends_at,
            kind=PURCHASE_PLAN_CHANGE,
            keeps_end_date=True,
            cycle=current.cycle,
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
    share = remaining / Decimal(str(cycle_length(current.cycle, current.months).total_seconds()))
    # A few minutes left would round to nothing, and a gateway cannot charge zero.
    return max(ROUNDING_STEP_TOMAN, _round_to_step(Decimal(price_per_cycle) * share))


def cycle_length(cycle: str, months: int = 1) -> timedelta:
    """How long one period lasts. A month is 31 days and twelve of them are a year."""
    if cycle == BillingCycle.YEARLY or months == 12:
        return timedelta(days=365)
    return timedelta(days=31 * months)


def current_period(workspace, now: datetime) -> Optional[tuple]:
    """The paid period a workspace is in, with the plan's proration mode."""
    subscription = (
        Subscription.objects.filter(
            started_q(now), workspace=workspace, status=SubscriptionStatus.ACTIVE, ends_at__gt=now
        )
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
        cycle_length=cycle_length(subscription.cycle, subscription.months)
        + timedelta(seconds=int(meta.get("carried_seconds", 0))),
        charge_toman=charge + int(meta.get("carried_value_toman", 0)),
        plan_code=subscription.plan.code,
        tier_rank=subscription.plan.tier_rank,
        seats=subscription.seats,
        cycle=subscription.cycle,
        months=subscription.months,
        discount_percent=subscription.term_discount_percent,
    )


def carry_over(now: datetime, subscription: Subscription) -> dict:
    """The unused part of a running subscription, to be stored on the transaction that adds to it."""
    current = period_of(subscription)
    return {
        "carried_seconds": int((current.ends_at - now).total_seconds()),
        "carried_value_toman": int(unused_value(now, current).to_integral_value(rounding=ROUND_HALF_UP)),
    }


def quote_for_workspace(
    *, workspace, plan, seats: int, cycle: str, months: int = 1, now: Optional[datetime] = None
) -> UpgradeQuote:
    """Quote buying ``plan`` for ``workspace``; raises ``RenewalLockedError`` inside the lock window."""
    now = now or timezone.now()
    # a yearly period is a whole year at its own price, with no term discount on top
    if cycle == BillingCycle.YEARLY:
        months = 1
    discounts = term_service.term_discounts()
    percent = 0 if cycle == BillingCycle.YEARLY else discounts.get(months, 0)
    found = current_period(workspace, now) if workspace is not None else None
    current, proration_mode = found if found is not None else (None, PRORATION_NO_EXTENSION)
    added_seats, added_price = 0, 0
    paid_until, current_cycle_price = None, None
    if current is not None:
        paid_until = Subscription.objects.filter(
            workspace=workspace, status=SubscriptionStatus.ACTIVE, ends_at__gt=now
        ).aggregate(latest=Max("ends_at"))["latest"]
        if current.cycle != BillingCycle.YEARLY:
            current_cycle_price = int(
                plan.calculate_subtotal(seats, current.cycle, current.months, discounts.get(current.months, 0))
            )
        elif plan.offers_cycle(current.cycle):
            current_cycle_price = int(plan.calculate_subtotal(seats, current.cycle))
        else:
            # the running cycle is yearly and the target is only sold by the month
            current_cycle_price = int(plan.calculate_subtotal(seats, BillingCycle.MONTHLY)) * 12
    if current is not None and current.plan_code == plan.code:
        added_seats = max(0, seats - current.seats)
        added_price = plan.extra_seats_cost(seats, current.cycle) - plan.extra_seats_cost(current.seats, current.cycle)
        if current.cycle != BillingCycle.YEARLY:
            added_price *= current.months
        # seats added to a period are sold at the discount that period was bought with
        added_price -= term_discount_toman(added_price, current.discount_percent)
    quote = quote_upgrade(
        now=now,
        current=current,
        target_plan_code=plan.code,
        target_tier_rank=plan.tier_rank,
        target_full_price_toman=int(plan.calculate_subtotal(seats, cycle, months, percent)),
        target_cycle_length=cycle_length(cycle, months),
        target_renew_lock_days=plan.renew_lock_days,
        proration_mode=proration_mode,
        target_added_seats=added_seats,
        added_seat_price_toman=added_price,
        target_seats=seats,
        paid_until=paid_until,
        target_current_cycle_price_toman=current_cycle_price,
    )
    if quote.kind == PURCHASE_SEAT_ADDON:
        return replace(quote, cycle=current.cycle, months=current.months, discount_percent=current.discount_percent)
    if quote.keeps_end_date:
        return replace(quote, months=current.months, discount_percent=discounts.get(current.months, 0))
    return replace(quote, months=months, discount_percent=percent)
