# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""How accurate estimates were: the spend of completed work items against their estimate."""

# Python imports
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable, NamedTuple, Optional

# Module imports
from plane.db.models.estimate import EstimateType

# time and cost are rarely hit to the cent, so they get this share of the estimate as room
TOLERANCE = Decimal("0.2")
TOLERANT_TYPES = (EstimateType.TIME, EstimateType.COST)
MISS_LIMIT = 5


class Reading(NamedTuple):
    """An estimate or a spend: how it is written, its number, and its place on the scale."""

    label: str
    amount: Optional[Decimal]
    key: Optional[int]


def _whole(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _has_number(reading) -> bool:
    return reading is not None and reading.amount is not None and reading.amount.is_finite()


def _is_estimate(estimate_type, reading) -> bool:
    if estimate_type == EstimateType.CATEGORIES:
        return reading is not None and reading.key is not None
    return _has_number(reading) and reading.amount > 0


def _is_spend(estimate_type, reading) -> bool:
    if estimate_type == EstimateType.CATEGORIES:
        return reading is not None and reading.key is not None
    # nothing spent is still a result, unlike an estimate of nothing
    return _has_number(reading) and reading.amount >= 0


def _difference(estimate_type, estimate: Reading, spend: Reading):
    if estimate_type == EstimateType.CATEGORIES:
        return spend.key - estimate.key
    return spend.amount - estimate.amount


def _verdict(estimate_type, estimate: Reading, spend: Reading) -> str:
    difference = _difference(estimate_type, estimate, spend)
    room = estimate.amount * TOLERANCE if estimate_type in TOLERANT_TYPES else 0
    if abs(difference) <= room:
        return "accurate"
    return "over" if difference > 0 else "under"


def classify(estimate_type: str, estimate: Optional[Reading], spend: Optional[Reading]) -> str:
    """What one completed work item tells: why it cannot be measured, or how its estimate turned out."""
    if not _is_estimate(estimate_type, estimate):
        return "without_estimate"
    if not _is_spend(estimate_type, spend):
        return "without_spend"
    return _verdict(estimate_type, estimate, spend)


def _by_estimate(estimate_type, measured) -> list:
    groups = {}
    for entry in measured:
        groups.setdefault(entry["estimate"].label, []).append(entry)

    def scale_order(label):
        estimate = groups[label][0]["estimate"]
        return estimate.key if estimate_type == EstimateType.CATEGORIES else estimate.amount

    rows = []
    for label in sorted(groups, key=scale_order):
        entries = groups[label]
        average = None
        if estimate_type != EstimateType.CATEGORIES:
            total = sum(entry["spend"].amount for entry in entries)
            average = float((total / len(entries)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        rows.append(
            {
                "label": label,
                "items": len(entries),
                **{
                    verdict: sum(1 for entry in entries if entry["verdict"] == verdict)
                    for verdict in ("accurate", "over", "under")
                },
                "average_spend": average,
            }
        )
    return rows


def _largest_misses(estimate_type, measured) -> list:
    categories = estimate_type == EstimateType.CATEGORIES
    misses = [entry for entry in measured if entry["verdict"] != "accurate"]

    def size(entry):
        difference = abs(_difference(estimate_type, entry["estimate"], entry["spend"]))
        return difference if categories else difference / entry["estimate"].amount

    misses.sort(key=lambda entry: (-size(entry), entry["item"]["sequence_id"]))
    rows = []
    for entry in misses[:MISS_LIMIT]:
        item, estimate, spend = entry["item"], entry["estimate"], entry["spend"]
        difference = _difference(estimate_type, estimate, spend)
        rows.append(
            {
                "id": item["id"],
                "name": item["name"],
                "sequence_id": item["sequence_id"],
                "estimate": estimate.label,
                "spend": spend.label,
                "deviation_percent": None if categories else _whole(difference / estimate.amount * 100),
                "steps": abs(difference) if categories else None,
            }
        )
    return rows


def build_estimate_accuracy(estimate_type: str, items: Iterable[dict]) -> dict:
    """The accuracy figures over completed work items, each with its ``estimate`` and ``spend`` reading."""
    completed = 0
    without_estimate = 0
    without_spend = 0
    measured = []
    for item in items:
        completed += 1
        estimate, spend = item["estimate"], item["spend"]
        verdict = classify(estimate_type, estimate, spend)
        if verdict == "without_estimate":
            without_estimate += 1
        elif verdict == "without_spend":
            without_spend += 1
        else:
            measured.append({"item": item, "estimate": estimate, "spend": spend, "verdict": verdict})

    counts = {
        verdict: sum(1 for entry in measured if entry["verdict"] == verdict)
        for verdict in ("accurate", "over", "under")
    }
    deviation = None
    if measured and estimate_type != EstimateType.CATEGORIES:
        estimated = sum(entry["estimate"].amount for entry in measured)
        spent = sum(entry["spend"].amount for entry in measured)
        deviation = _whole((spent - estimated) / estimated * 100)

    return {
        "completed": completed,
        "without_estimate": without_estimate,
        "without_spend": without_spend,
        "measured": len(measured),
        **counts,
        "accurate_percent": _whole(Decimal(counts["accurate"] * 100) / len(measured)) if measured else None,
        "total_deviation_percent": deviation,
        "by_estimate": _by_estimate(estimate_type, measured),
        "largest_misses": _largest_misses(estimate_type, measured),
    }
