# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Token quota in three layers (instance, workspace, member) over three windows at once.

A call is reserved before it is made: one Valkey script checks every limit and counts the
reservation on all of them, or on none. The answer settles it to what was really used.
The ledger (``AIUsage``) is the record; counters that were lost are rebuilt from it.
When Valkey cannot be reached the call is not made."""

# Python imports
import json
import time
import zoneinfo
from dataclasses import dataclass
from datetime import datetime, timedelta

# Django imports
from django.db import transaction
from django.db.models import F, Q, Sum
from django.db.models.signals import post_delete, post_save
from django.utils import timezone

# Module imports
from plane.ai import packs
from plane.billing.models import (
    FeatureFlag,
    Plan,
    PlanFeatureFlag,
    Subscription,
    WorkspaceFeatureFlag,
)
from plane.billing.services.entitlements import resolve_grants
from plane.db.models import AIMemberQuota, AIQuotaSettings, AIUsage, AIWorkspaceQuota, DomainEvent
from plane.settings.redis import redis_instance

WINDOWS = ("5h", "daily", "weekly")
FLAGS = {"5h": "ai_tokens_5h", "daily": "ai_tokens_daily", "weekly": "ai_tokens_weekly"}
BUCKET_SECONDS = 300
BUCKETS = 60  # five hours
MAX_TOKENS = 10**15
NONE = -1
SKIP = -2

READY = "aiq:ready"
REBUILD_LOCK = "aiq:rebuild"
COUNTERS = "aiq:c:"
LIMITS_GENERATION = "aiq:limits-generation"
LIMITS_LIFE = 30

# KEYS: the ready marker, then (5 hour hash, day, week) per scope.
# ARGV: the bucket, the amount, then (5 hour, day, week limits; -1 is none) per scope.
RESERVE = """
if redis.call('EXISTS', KEYS[1]) == 0 then return {'rebuild'} end
local bucket, amount = tonumber(ARGV[1]), tonumber(ARGV[2])
local scopes = (#KEYS - 1) / 3
for s = 0, scopes - 1 do
  local hash = KEYS[2 + s * 3]
  local fields, live, used = redis.call('HGETALL', hash), {}, 0
  for i = 1, #fields, 2 do
    local b, v = tonumber(fields[i]), tonumber(fields[i + 1])
    if b > bucket - 60 then
      live[#live + 1] = {b, v}
      used = used + v
    else
      redis.call('HDEL', hash, fields[i])
    end
  end
  -- -2 means this call does not count in that window at all
  -- the longest window first: it is the one that keeps the caller waiting
  for w = 2, 1, -1 do
    local limit = tonumber(ARGV[3 + s * 3 + w])
    if limit >= 0 and tonumber(redis.call('GET', KEYS[2 + s * 3 + w]) or '0') + amount > limit then
      return {'full', s, w, 0}
    end
  end
  local limit = tonumber(ARGV[3 + s * 3])
  if limit >= 0 and used + amount > limit then
    table.sort(live, function(a, b) return a[1] < b[1] end)
    local free, left = 0, used
    for _, entry in ipairs(live) do
      left = left - entry[2]
      if left + amount <= limit then
        free = (entry[1] + 60) * 300
        break
      end
    end
    return {'full', s, 0, free}
  end
end
for s = 0, scopes - 1 do
  if tonumber(ARGV[3 + s * 3]) ~= -2 then
    redis.call('HINCRBY', KEYS[2 + s * 3], ARGV[1], amount)
    redis.call('EXPIRE', KEYS[2 + s * 3], 21600)
  end
  if tonumber(ARGV[4 + s * 3]) ~= -2 then
    redis.call('INCRBY', KEYS[3 + s * 3], amount)
    redis.call('EXPIRE', KEYS[3 + s * 3], 172800)
  end
  if tonumber(ARGV[5 + s * 3]) ~= -2 then
    redis.call('INCRBY', KEYS[4 + s * 3], amount)
    redis.call('EXPIRE', KEYS[4 + s * 3], 691200)
  end
end
return {'ok'}
"""

# Same keys. ARGV: the bucket of the reservation, the difference, then 1 or 0 per counter key.
ADJUST = """
if redis.call('EXISTS', KEYS[1]) == 0 then return 0 end
for k = 2, #KEYS do
  if ARGV[k + 1] == '1' then
    if (k - 2) % 3 == 0 then
      if redis.call('HEXISTS', KEYS[k], ARGV[1]) == 1 then redis.call('HINCRBY', KEYS[k], ARGV[1], ARGV[2]) end
    elseif redis.call('EXISTS', KEYS[k]) == 1 then
      redis.call('INCRBY', KEYS[k], ARGV[2])
    end
  end
end
return 1
"""


class QuotaExceeded(Exception):
    """``scope`` is instance, workspace or member; ``resets_at`` is None when the call can never fit."""

    code = "ai_quota_exhausted"

    def __init__(self, scope: str, window: str, resets_at):
        super().__init__(f"The {window} token quota of the {scope} is used up")
        self.scope, self.window, self.resets_at = scope, window, resets_at

    def body(self) -> dict:
        return {
            "error": str(self),
            "code": self.code,
            "scope": self.scope,
            "window": self.window,
            "resets_at": self.resets_at.isoformat() if self.resets_at else None,
        }


@dataclass
class Reservation:
    usage_id: int
    amount: int
    bucket: int
    keys: list
    counted: list


def quota_settings() -> AIQuotaSettings:
    return AIQuotaSettings.objects.order_by("created_at").first() or AIQuotaSettings()


def workspace_limits(workspace, config=None) -> dict:
    """``_read_workspace_limits``, kept in Valkey: finding a workspace's plan is what a call would
    otherwise spend most of its time on. A change to anything they come from moves the generation
    on; the short life covers what changes with the clock (an ending subscription) or by a bulk write."""
    redis = redis_instance()
    key = f"aiq:limits:{workspace.id}"
    generation, kept = redis.mget(LIMITS_GENERATION, key)
    generation = (generation or b"0").decode()
    if kept is not None:
        stamp, _, body = kept.decode().partition(" ")
        if stamp == generation:
            return json.loads(body)
    limits = _read_workspace_limits(workspace, config)
    redis.set(key, f"{generation} {json.dumps(limits)}", ex=LIMITS_LIFE)
    return limits


def _forget_limits(**_) -> None:
    redis_instance().incr(LIMITS_GENERATION)


for _source in (
    AIQuotaSettings,
    AIWorkspaceQuota,
    FeatureFlag,
    Plan,
    PlanFeatureFlag,
    Subscription,
    WorkspaceFeatureFlag,
):
    post_save.connect(_forget_limits, sender=_source, dispatch_uid=f"ai-limits-save-{_source.__name__}")
    post_delete.connect(_forget_limits, sender=_source, dispatch_uid=f"ai-limits-delete-{_source.__name__}")


def _read_workspace_limits(workspace, config=None) -> dict:
    """The instance admin's figure, else the plan's, else the default. A plan without the flag gives 0."""
    config = config or quota_settings()
    own = AIWorkspaceQuota.objects.filter(workspace=workspace).first()
    limits = {window: getattr(own, f"tokens_{window}", None) for window in WINDOWS}
    unset = {window: FLAGS[window] for window in WINDOWS if limits[window] is None}
    grants = resolve_grants(workspace, list(unset.values())) if unset else {}
    # no grant and no flag means either no such flag (the default applies) or one withheld (nothing)
    missing = [code for code in unset.values() if grants[code][0] is None]
    withheld = set(FeatureFlag.objects.filter(code__in=missing).values_list("code", flat=True)) if missing else set()
    for window, code in unset.items():
        flag, grant = grants[code]
        if code in withheld:
            limits[window] = 0
        elif flag is not None and flag.limit_type == "number" and grant is not None and grant.limit_value is not None:
            limits[window] = grant.limit_value
        else:
            limits[window] = getattr(config, f"default_{window}")
    return limits


def member_limits(workspace, user) -> dict:
    # their own row, else the one for everyone: a null member sorts last
    row = (
        AIMemberQuota.objects.filter(workspace=workspace)
        .filter(Q(member=user) | Q(member__isnull=True))
        .order_by(F("member").asc(nulls_last=True))
        .first()
    )
    return {window: getattr(row, f"tokens_{window}", None) for window in WINDOWS}


def instance_limits(config=None) -> dict:
    config = config or quota_settings()
    return {window: getattr(config, f"capacity_{window}") for window in WINDOWS}


def _periods(now: datetime, config):
    """The names and ends of the current day and week, in the configured time zone."""
    local = now.astimezone(zoneinfo.ZoneInfo(config.timezone))
    day = local.replace(hour=0, minute=0, second=0, microsecond=0)
    week = day - timedelta(days=(day.weekday() - config.week_start) % 7)
    return {"daily": (day, day + timedelta(days=1)), "weekly": (week, week + timedelta(days=7))}


def _bucket(moment: datetime) -> int:
    return int(moment.timestamp()) // BUCKET_SECONDS


def _keys(scope: str, periods: dict) -> list:
    return [
        f"{COUNTERS}{scope}:h",
        f"{COUNTERS}{scope}:d:{periods['daily'][0]:%Y%m%d}",
        f"{COUNTERS}{scope}:w:{periods['weekly'][0]:%Y%m%d}",
    ]


def _scopes(workspace_id, user_id) -> list:
    """Narrowest first, so a refusal names the limit closest to the caller."""
    scopes = [("member", f"u:{workspace_id}:{user_id}")] if user_id else []
    return scopes + [("workspace", f"w:{workspace_id}"), ("instance", "system")]


def forget_counters() -> None:
    """The next call counts the ledger again, e.g. after the time zone or week start changed."""
    redis_instance().delete(READY)


def rebuild(redis, config=None) -> None:
    """Counts the ledger back into Valkey. One caller does it; the others wait for the marker."""
    if not redis.set(REBUILD_LOCK, 1, nx=True, ex=60):
        for _ in range(200):
            if redis.exists(READY):
                return
            time.sleep(0.05)
        raise RuntimeError("The quota counters are being rebuilt")
    try:
        config = config or quota_settings()
        now = timezone.now()
        periods = _periods(now, config)
        five_hours_ago = now - timedelta(seconds=BUCKET_SECONDS * BUCKETS)
        since = min(periods["weekly"][0], five_hours_ago)

        for key in redis.scan_iter(f"{COUNTERS}*", count=500):
            redis.delete(key)

        hashes, totals = {}, {}
        rows = AIUsage.objects.filter(created_at__gte=since).values_list(
            "workspace_id", "user_id", "tokens", "created_at", "funding", "member_counted"
        )
        for workspace_id, user_id, tokens, created_at, funding, member_counted in rows.iterator():
            for name, scope in _scopes(workspace_id, user_id):
                in_5h, in_day, in_week = _counted(name, funding, member_counted)
                hash_key, day_key, week_key = _keys(scope, periods)
                if in_5h and created_at > five_hours_ago:
                    fields = hashes.setdefault(hash_key, {})
                    fields[_bucket(created_at)] = fields.get(_bucket(created_at), 0) + tokens
                if in_day and created_at >= periods["daily"][0]:
                    totals[(day_key, 172800)] = totals.get((day_key, 172800), 0) + tokens
                if in_week and created_at >= periods["weekly"][0]:
                    totals[(week_key, 691200)] = totals.get((week_key, 691200), 0) + tokens

        pipe = redis.pipeline()
        for key, fields in hashes.items():
            pipe.hset(key, mapping=fields)
            pipe.expire(key, 21600)
        for (key, ttl), total in totals.items():
            pipe.set(key, total, ex=ttl)
        pipe.set(READY, 1)
        pipe.execute()
    finally:
        redis.delete(REBUILD_LOCK)


def _counted(scope: str, funding: str, member_counted: bool) -> tuple:
    """In which of the three windows of this scope a call counts."""
    if scope == "workspace" and funding != AIUsage.Funding.PLAN:
        return (funding == AIUsage.Funding.PACK_5H, False, False)
    if scope == "member" and not member_counted:
        return (False, False, False)
    return (True, True, True)


def _count(workspace, user, amount, model, config, funding, member_counted) -> Reservation:
    """Checks and counts in one step, and writes the ledger row."""
    now = timezone.now()
    periods = _periods(now, config)
    scopes = _scopes(workspace.id, user.id if user else None)
    limits = {"instance": instance_limits(config)}
    if funding != AIUsage.Funding.PACK:
        limits["workspace"] = workspace_limits(workspace, config)
    if user and member_counted:
        limits["member"] = member_limits(workspace, user)

    keys, args, counted = [READY], [_bucket(now), amount], []
    for name, scope in scopes:
        keys += _keys(scope, periods)
        for window, counts in zip(WINDOWS, _counted(name, funding, member_counted)):
            limit = limits.get(name, {}).get(window)
            args.append(SKIP if not counts else NONE if limit is None else limit)
            counted.append(int(counts))

    redis = redis_instance()
    script = redis.register_script(RESERVE)
    result = script(keys=keys, args=args)
    if result[0] == b"rebuild":
        rebuild(redis, config)
        result = script(keys=keys, args=args)

    if result[0] != b"ok":
        name, window = scopes[result[1]][0], WINDOWS[result[2]]
        if amount > limits[name][window]:
            resets_at = None
        elif window == "5h":
            resets_at = datetime.fromtimestamp(result[3], tz=zoneinfo.ZoneInfo(config.timezone))
        else:
            resets_at = periods[window][1]
        raise QuotaExceeded(name, window, resets_at)

    try:
        usage = AIUsage.objects.create(
            workspace=workspace,
            user=user,
            model=model,
            tokens=amount,
            created_at=now,
            funding=funding,
            member_counted=member_counted,
        )
    except Exception:
        redis.register_script(ADJUST)(keys=keys, args=[_bucket(now), -amount, *counted])
        raise
    return Reservation(usage_id=usage.id, amount=amount, bucket=_bucket(now), keys=keys, counted=counted)


def _from_packs(workspace, user, amount, model, config, before_plan_only=False):
    """A reservation paid by bought packs, or None when they cannot cover it."""
    # most workspaces hold none: no transaction is opened to find that out
    held_packs = packs.usable(workspace)
    if before_plan_only:
        held_packs = held_packs.filter(before_plan=True)
    if not held_packs.exists():
        return None
    with transaction.atomic():
        rows = packs.usable(workspace).select_for_update()
        if before_plan_only:
            rows = rows.filter(before_plan=True)
        rows = list(rows)
        if not rows:
            return None
        # packs are spent together only when they are bound by the same rules
        first = rows[0]
        rows = [r for r in rows if (r.windows, r.member_cap_applies) == (first.windows, first.member_cap_applies)]
        if sum(row.remaining for row in rows) < amount:
            return None
        funding = AIUsage.Funding.PACK_5H if first.windows == "only_5h" else AIUsage.Funding.PACK
        try:
            held = _count(workspace, user, amount, model, config, funding, first.member_cap_applies)
        except QuotaExceeded:
            return None
        packs.draw(rows, amount, held.usage_id)
        return held


def reserve(workspace, user, amount: int, model=None) -> Reservation:
    """Counts ``amount`` against every layer, or raises QuotaExceeded and counts nothing.

    Packs bought to be used first are used first; the others once the plan's share cannot take it."""
    config = quota_settings()
    held = _from_packs(workspace, user, amount, model, config, before_plan_only=True)
    if held:
        return held
    try:
        return _count(workspace, user, amount, model, config, AIUsage.Funding.PLAN, True)
    except QuotaExceeded as refused:
        if refused.scope != "instance":
            held = _from_packs(workspace, user, amount, model, config)
            if held:
                return held
        _announce(redis_instance(), workspace, user, refused.scope, refused.window, refused.resets_at)
        raise


def settle(reservation: Reservation, input_tokens: int, output_tokens: int) -> None:
    """What the call really used. A second settlement of the same reservation changes nothing."""
    _finish(reservation, AIUsage.State.SETTLED, input_tokens + output_tokens, input_tokens, output_tokens)


def release(reservation: Reservation) -> None:
    """The call was never answered, so it used nothing."""
    _finish(reservation, AIUsage.State.RELEASED, 0, 0, 0)


def _finish(reservation, state, tokens, input_tokens, output_tokens) -> None:
    updated = AIUsage.objects.filter(pk=reservation.usage_id, state=AIUsage.State.RESERVED).update(
        state=state, tokens=tokens, input_tokens=input_tokens, output_tokens=output_tokens
    )
    if updated and tokens != reservation.amount:
        difference = tokens - reservation.amount
        packs.correct(reservation.usage_id, difference)
        redis_instance().register_script(ADJUST)(
            keys=reservation.keys, args=[reservation.bucket, difference, *reservation.counted]
        )


def usage(workspace, user=None, instance=False) -> dict:
    """Per window: the limit, what is counted, what is left and when it starts to come free."""
    config = quota_settings()
    now = timezone.now()
    periods = _periods(now, config)
    redis = redis_instance()
    if not redis.exists(READY):
        rebuild(redis, config)

    if instance:
        scope, limits = "system", instance_limits(config)
    elif user:
        scope, limits = f"u:{workspace.id}:{user.id}", member_limits(workspace, user)
    else:
        scope, limits = f"w:{workspace.id}", workspace_limits(workspace, config)

    hash_key, day_key, week_key = _keys(scope, periods)
    oldest = _bucket(now) - BUCKETS
    live = {int(b): int(v) for b, v in redis.hgetall(hash_key).items() if int(b) > oldest}
    used = {"5h": sum(live.values()), "daily": int(redis.get(day_key) or 0), "weekly": int(redis.get(week_key) or 0)}
    resets = {
        "5h": datetime.fromtimestamp((min(live) + BUCKETS) * BUCKET_SECONDS, tz=zoneinfo.ZoneInfo(config.timezone))
        if live
        else None,
        "daily": periods["daily"][1],
        "weekly": periods["weekly"][1],
    }
    return {
        window: {
            "limit": limits[window],
            "used": used[window],
            "remaining": None if limits[window] is None else max(limits[window] - used[window], 0),
            "resets_at": resets[window].isoformat() if resets[window] else None,
        }
        for window in WINDOWS
    }


def spent_by(field: str, rows=None, config=None) -> dict:
    """From the ledger: per value of ``field``, the tokens counted in each current window."""
    config = config or quota_settings()
    now = timezone.now()
    periods = _periods(now, config)
    since = {
        "5h": now - timedelta(seconds=BUCKET_SECONDS * BUCKETS),
        "daily": periods["daily"][0],
        "weekly": periods["weekly"][0],
    }
    rows = AIUsage.objects.all() if rows is None else rows
    sums = {window: Sum("tokens", filter=Q(created_at__gte=start), default=0) for window, start in since.items()}
    totals = (
        rows.filter(created_at__gte=min(since.values()))
        .values(field)
        .annotate(**{f"w_{w}": v for w, v in sums.items()})
    )
    return {row[field]: {window: row[f"w_{window}"] for window in WINDOWS} for row in totals}


def token_fields(data) -> dict:
    """``tokens_5h``, ``tokens_daily`` and ``tokens_weekly`` of a request; null means no figure."""
    values = {}
    for window in WINDOWS:
        value = data.get(f"tokens_{window}")
        if value is not None and (type(value) is not int or not 0 <= value <= MAX_TOKENS):
            raise ValueError(f"tokens_{window} must be a whole number or null")
        values[f"tokens_{window}"] = value
    return values


def as_tokens(row) -> dict:
    return {f"tokens_{window}": getattr(row, f"tokens_{window}", None) for window in WINDOWS}


def _announce(redis, workspace, user, scope, window, resets_at) -> None:
    """One ``ai.quota_exhausted`` event an hour for each limit that is hit."""
    who = user.id if scope == "member" and user else workspace.id
    if not redis.set(f"aiq:told:{scope}:{who}:{window}", 1, nx=True, ex=3600):
        return
    DomainEvent.objects.create(
        type="ai.quota_exhausted",
        workspace_id=workspace.id,
        entity_type="workspace",
        entity_id=workspace.id,
        actor_type="user" if user else "system",
        actor_id=user.id if user else None,
        origin="api",
        current={"scope": scope, "window": window, "resets_at": resets_at.isoformat() if resets_at else None},
    )
