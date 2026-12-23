/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useMemo, useState } from "react";
import useSWR from "swr";
import { BillingService, BILLING_PLANS, BILLING_FEATURE_FLAGS, BILLING_PLAN_FEATURE_FLAGS } from "@plane/services";
import type {
  TBillingPlan,
  TBillingPlanPayload,
  TFeatureFlag,
  TPlanFeatureFlag,
  TPlanFeatureFlagGrantInput,
} from "@plane/types";
import {
  AlertDialog,
  AlertDialogActions,
  AlertDialogBody,
  AlertDialogClose,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogHeader,
  AlertDialogIcon,
  AlertDialogIntro,
  AlertDialogTitle,
} from "@makeplane/propel/components/alert-dialog";
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogHeading,
  DialogHeader,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { Icon } from "@makeplane/propel/components/icon";
import { Input } from "@makeplane/propel/components/input";
import { InputField } from "@makeplane/propel/components/input-field";
import { Switch } from "@makeplane/propel/components/switch";
import { TextArea, TextAreaGroup } from "@makeplane/propel/components/text-area";
import { AddOutline } from "@makeplane/propel/icons";
import { setToast } from "@plane/blocks/toast";

import type { TAdminMessageKey } from "@/i18n/admin-messages";

import { BillingRTLFrame, BillingSection } from "../components/billing-layout";
import { TermDiscounts } from "../components/term-discounts";
import { SMS_EVENT_LABEL_KEYS } from "../constants";
import { useBillingFormat } from "../use-billing-format";
import { isOnByDefault, planFlagState } from "@/lib/feature-flags";
import { groupFlags } from "@/lib/feature-packages";
import { getErrorMessage, toSafeNumber } from "../utils";

type TPlanForm = {
  access_level: string;
  code: string;
  description: string;
  features: string;
  included_seats: string;
  is_active: boolean;
  max_seats: string;
  min_seats: string;
  monthly_price_toman: string;
  name: string;
  per_seat_price_toman: string;
  /** Event code to the Toman price typed for it, as a string so the field can be empty. */
  sms_prices: Record<string, string>;
  sort_order: string;
  yearly_price_toman: string;
};

/**
 * A row of the plan form and the payload the save sends are the same shape, so
 * the type lives with the API instead of being restated here -- a second
 * definition is one field away from a form that sends what the backend ignores.
 */
type TFeatureFlagGrant = TPlanFeatureFlagGrantInput;

/** The events the SMS price fields cover, in the order they are rendered. */
const SMS_PRICE_EVENTS = Object.keys(SMS_EVENT_LABEL_KEYS);

/** One empty field per known event: an absent key and a blank input mean the same thing here. */
const emptySmsPrices = (): Record<string, string> => Object.fromEntries(SMS_PRICE_EVENTS.map((event) => [event, ""]));

const emptyForm = (): TPlanForm => ({
  access_level: "",
  code: "",
  description: "",
  features: "",
  included_seats: "0",
  is_active: true,
  max_seats: "100",
  min_seats: "1",
  monthly_price_toman: "0",
  name: "",
  per_seat_price_toman: "0",
  sms_prices: emptySmsPrices(),
  sort_order: "0",
  yearly_price_toman: "0",
});

const toForm = (plan?: TBillingPlan): TPlanForm =>
  plan
    ? {
        access_level: plan.access_level ?? "",
        code: plan.code,
        description: plan.description ?? "",
        features: (plan.features ?? []).join("، "),
        included_seats: plan.included_seats.toString(),
        is_active: plan.is_active,
        max_seats: plan.max_seats.toString(),
        min_seats: plan.min_seats.toString(),
        monthly_price_toman: plan.monthly_price_toman.toString(),
        name: plan.name,
        per_seat_price_toman: plan.per_seat_price_toman.toString(),
        // Spread over the blank map rather than replacing it, so a plan priced
        // for an event this build does not know about keeps its field instead
        // of losing it the next time an admin saves the plan.
        sms_prices: {
          ...emptySmsPrices(),
          ...Object.fromEntries(
            Object.entries(plan.sms_prices ?? {}).map(([event, price]) => [event, price.toString()])
          ),
        },
        sort_order: plan.sort_order.toString(),
        yearly_price_toman: plan.yearly_price_toman.toString(),
      }
    : emptyForm();

/**
 * The per-event SMS prices the plan stores, as Toman amounts.
 *
 * A blank field or a zero means the event is free, and free is sent as the
 * ABSENCE of an entry rather than a stored zero: the delivery path reads the map
 * event by event, where a missing key and a zero behave identically, but a
 * stored zero makes the blob say something it does not mean and makes the
 * plan card list a price it will never charge.
 *
 * A negative amount is dropped for the same reason rather than sent: the charge
 * path treats one as free, so storing it would leave a number in the blob that
 * contradicts what the code does with it.
 */
const parseSmsPrices = (prices: Record<string, string>): Record<string, number> => {
  const parsed: Record<string, number> = {};
  for (const [event, value] of Object.entries(prices)) {
    const typed = value.trim();
    if (typed === "") continue;
    const amount = Number.parseInt(typed, 10);
    if (!Number.isFinite(amount) || amount <= 0) continue;
    parsed[event] = amount;
  }
  return parsed;
};

const toPayload = (form: TPlanForm): TBillingPlanPayload => ({
  access_level: form.access_level.trim(),
  code: form.code.trim(),
  currency: "IRT",
  description: form.description.trim(),
  features: form.features
    .split(/[،,\n]/)
    .map((feature) => feature.trim())
    .filter(Boolean),
  included_seats: toSafeNumber(form.included_seats),
  is_active: form.is_active,
  max_seats: toSafeNumber(form.max_seats),
  min_seats: toSafeNumber(form.min_seats),
  monthly_price_toman: toSafeNumber(form.monthly_price_toman),
  name: form.name.trim(),
  per_seat_price_toman: toSafeNumber(form.per_seat_price_toman),
  sms_prices: parseSmsPrices(form.sms_prices),
  sort_order: toSafeNumber(form.sort_order),
  yearly_price_toman: toSafeNumber(form.yearly_price_toman),
});

// ``sms_prices`` is excluded because it is the one field whose value is not a
// string: it has its own per-event section, and leaving it in this list would
// make ``form[field.key]`` a string or a map in every one of them.
const TEXT_FIELDS: ReadonlyArray<{
  key: keyof Omit<TPlanForm, "is_active" | "sms_prices">;
  labelKey: TAdminMessageKey;
  placeholderKey?: TAdminMessageKey;
  placeholder?: string;
  type?: "number";
}> = [
  { key: "name", labelKey: "plans.field.name", placeholderKey: "plans.placeholder.name" },
  { key: "access_level", labelKey: "plans.field.access_level", placeholder: "pro" },
  { key: "monthly_price_toman", labelKey: "plans.field.monthly_price", placeholder: "0", type: "number" },
  { key: "yearly_price_toman", labelKey: "plans.field.yearly_price", placeholder: "0", type: "number" },
  { key: "per_seat_price_toman", labelKey: "plans.field.per_seat_price", placeholder: "0", type: "number" },
  { key: "included_seats", labelKey: "plans.field.included_seats", placeholder: "0", type: "number" },
  { key: "min_seats", labelKey: "plans.field.min_seats", placeholder: "1", type: "number" },
  { key: "max_seats", labelKey: "plans.field.max_seats", placeholder: "100", type: "number" },
  { key: "sort_order", labelKey: "plans.field.sort_order", placeholder: "0", type: "number" },
];

/**
 * The create and edit forms are the exact same field set, so both dialogs render this component and
 * only differ in whether the plan code stays editable.
 */
function PlanFormFields({
  form,
  idPrefix,
  onChange,
}: {
  form: TPlanForm;
  idPrefix: string;
  onChange: (next: TPlanForm) => void;
}) {
  const { t } = useBillingFormat();
  const fieldId = (key: string) => `${idPrefix}-plan-${key}`;
  const smsName = (code: string) => (SMS_EVENT_LABEL_KEYS[code] ? t(SMS_EVENT_LABEL_KEYS[code]) : code);

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      {TEXT_FIELDS.map((field) => (
        <div key={field.key} className="flex flex-col gap-1">
          <label className="text-13 text-tertiary" htmlFor={fieldId(field.key)}>
            {t(field.labelKey)}
          </label>
          <Input
            id={fieldId(field.key)}
            name={field.key}
            size="lg"
            type={field.type}
            placeholder={field.placeholderKey ? t(field.placeholderKey) : field.placeholder}
            value={form[field.key]}
            onChange={(event) => onChange({ ...form, [field.key]: event.target.value })}
          />
        </div>
      ))}

      <div className="flex flex-col gap-1 sm:col-span-2">
        <label className="text-13 text-tertiary" htmlFor={fieldId("description")}>
          {t("plans.field.description")}
        </label>
        <TextAreaGroup resize="none">
          <TextArea
            id={fieldId("description")}
            name="description"
            size="lg"
            surface="field"
            autoResize
            maxRows={4}
            placeholder={t("plans.placeholder.description")}
            value={form.description}
            onChange={(event) => onChange({ ...form, description: event.target.value })}
          />
        </TextAreaGroup>
      </div>

      <div className="flex flex-col gap-1 sm:col-span-2">
        <label className="text-13 text-tertiary" htmlFor={fieldId("features")}>
          {t("plans.field.features")}
        </label>
        <TextAreaGroup resize="none">
          <TextArea
            id={fieldId("features")}
            name="features"
            size="lg"
            surface="field"
            autoResize
            maxRows={5}
            placeholder={t("plans.placeholder.features")}
            value={form.features}
            onChange={(event) => onChange({ ...form, features: event.target.value })}
          />
        </TextAreaGroup>
      </div>

      <div className="flex flex-col gap-3 sm:col-span-2">
        <div className="flex flex-col gap-1">
          <span className="text-13 text-tertiary">{t("plans.sms.title")}</span>
          <span className="text-12 text-tertiary">{t("plans.sms.note")}</span>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {SMS_PRICE_EVENTS.map((code) => (
            <div key={code} className="flex flex-col gap-1">
              <label className="text-13 text-tertiary" htmlFor={fieldId(`sms-${code}`)}>
                {smsName(code)}
              </label>
              <Input
                id={fieldId(`sms-${code}`)}
                name={`sms_prices.${code}`}
                type="number"
                size="lg"
                placeholder={t("plans.sms.free")}
                value={form.sms_prices[code] ?? ""}
                onChange={(event) =>
                  onChange({ ...form, sms_prices: { ...form.sms_prices, [code]: event.target.value } })
                }
              />
            </div>
          ))}
        </div>
      </div>

      <div className="flex items-center gap-2 text-13 text-secondary sm:col-span-2">
        <Switch
          id={fieldId("is-active")}
          size="sm"
          checked={form.is_active}
          onCheckedChange={(checked: boolean) => onChange({ ...form, is_active: checked })}
          aria-label={t("plans.aria.active")}
        />
        <label className="cursor-pointer" htmlFor={fieldId("is-active")}>
          {t("plans.field.is_active")}
        </label>
      </div>
    </div>
  );
}

function FeatureFlagsSection({
  flags,
  grants,
  onUpdateGrant,
  isPending,
}: {
  flags: TFeatureFlag[];
  grants: TFeatureFlagGrant[];
  onUpdateGrant: (flag: TFeatureFlag, grant: Partial<TFeatureFlagGrant>) => void;
  isPending: boolean;
}) {
  const { t, formatNumber } = useBillingFormat();
  const { sections, others } = useMemo(() => groupFlags(flags), [flags]);
  const grantMap = useMemo(() => new Map(grants.map((g) => [g.feature_flag_code, g])), [grants]);

  const renderFlag = (flag: TFeatureFlag) => {
    const grant = grantMap.get(flag.code);
    const { enabled, fromDefault } = planFlagState(flag, grant);

    return (
      <div key={flag.id} className="rounded-custom flex flex-col gap-1.5 border border-subtle p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <span className="truncate text-13 text-primary">{flag.name}</span>
            <span className="font-mono text-11 text-tertiary">{flag.code}</span>
          </div>
          <Badge
            size="xs"
            variant="info"
            label={
              flag.limit_type === "boolean"
                ? t("plans.flags.type.boolean")
                : flag.limit_type === "number"
                  ? t("plans.flags.type.number")
                  : t("plans.flags.type.unlimited")
            }
          />
        </div>

        {fromDefault && <span className="text-11 text-tertiary">{t("plans.flags.from_default")}</span>}

        <div className="flex items-center gap-2">
          <Switch
            size="sm"
            checked={enabled}
            onCheckedChange={(checked) => onUpdateGrant(flag, { is_enabled: checked })}
            disabled={isPending}
            aria-label={flag.name}
          />
          {flag.limit_type === "number" && (
            <>
              <InputField
                type="number"
                min={0}
                size="lg"
                orientation="vertical"
                value={
                  grant?.limit_value !== null && grant?.limit_value !== undefined ? grant.limit_value.toString() : ""
                }
                onChange={(event) => {
                  const value = event.target.value;
                  if (value === "") {
                    onUpdateGrant(flag, { limit_value: null });
                  } else {
                    const num = Number(value);
                    if (!Number.isNaN(num)) {
                      onUpdateGrant(flag, { limit_value: num });
                    }
                  }
                }}
                disabled={isPending}
                placeholder={t("plans.flags.limit_placeholder")}
                aria-label={t("plans.flags.limit_aria", { name: flag.name })}
              />
              {flag.unit_label && <span className="text-13 text-tertiary">{flag.unit_label}</span>}
              {enabled && (grant?.limit_value ?? null) === null && !isOnByDefault(flag) && (
                <span className="text-12 text-danger-primary">{t("plans.flags.limit_required")}</span>
              )}
            </>
          )}
        </div>
      </div>
    );
  };

  const renderPackage = (key: string, label: string, members: TFeatureFlag[]) => {
    const states = members.map((flag) => ({ flag, ...planFlagState(flag, grantMap.get(flag.code)) }));
    const on = states.filter((state) => state.enabled).length;
    const off = states.filter((state) => !state.enabled).map((state) => state.flag.name);

    return (
      <div key={key} className="rounded-custom flex flex-col gap-1.5 border border-subtle p-3">
        <div className="flex items-center justify-between gap-2">
          <span className="text-13 text-primary">{label}</span>
          <Switch
            size="sm"
            checked={on === members.length}
            onCheckedChange={(checked) => members.forEach((flag) => onUpdateGrant(flag, { is_enabled: checked }))}
            disabled={isPending}
            aria-label={label}
          />
        </div>
        {/* the names are stored in one language, so the line takes its direction from them */}
        <span dir="auto" className="text-11 text-tertiary">
          {members.map((flag) => flag.name).join(" · ")}
        </span>
        {on > 0 && off.length > 0 && (
          <span className="text-11 text-warning-primary">
            {t("plans.packages.partly", {
              on: formatNumber(on),
              total: formatNumber(members.length),
              off: off.join(" · "),
            })}
          </span>
        )}
        {states.every((state) => state.fromDefault) && (
          <span className="text-11 text-tertiary">{t("plans.flags.from_default")}</span>
        )}
      </div>
    );
  };

  return (
    <BillingSection title={t("plans.flags.title")}>
      <div className="rounded-custom mb-4 border border-warning-subtle bg-warning-subtle px-4 py-3 text-13 text-warning-primary">
        {t("plans.flags.warning")}
      </div>
      {sections.map((section) => (
        <div key={section.key} className="mb-4">
          <h3 className="mb-2 text-12 text-tertiary">{t(section.labelKey)}</h3>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {section.packages.map((item) =>
              // a countable limit needs its own field, so such a flag keeps its own row
              item.members.some((flag) => flag.limit_type === "number")
                ? item.members.map(renderFlag)
                : renderPackage(item.key, t(item.labelKey), item.members)
            )}
          </div>
        </div>
      ))}
      {others.length > 0 && (
        <div className="mb-4">
          <h3 className="mb-2 text-12 text-tertiary">{t("plans.packages.section.other")}</h3>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">{others.map(renderFlag)}</div>
        </div>
      )}
    </BillingSection>
  );
}

function PlanStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <dt className="text-12 text-tertiary">{label}</dt>
      <dd className="text-body-sm-semibold break-words text-primary">{value}</dd>
    </div>
  );
}

function PlanCard({
  plan,
  isPending,
  onDelete,
  onEdit,
  onToggleActive,
}: {
  plan: TBillingPlan;
  isPending: boolean;
  onDelete: (plan: TBillingPlan) => void;
  onEdit: (plan: TBillingPlan) => void;
  onToggleActive: (plan: TBillingPlan) => void;
}) {
  const { t, formatNumber, formatToman } = useBillingFormat();
  const smsName = (code: string) => (SMS_EVENT_LABEL_KEYS[code] ? t(SMS_EVENT_LABEL_KEYS[code]) : code);
  // De-duplicated so each chip keeps a stable, data-derived key even when a feature was entered twice.
  const features = Array.from(new Set(plan.features ?? []));
  // What this plan charges per SMS event. An empty map is the honest thing to
  // show for a plan that prices nothing, so the section is omitted entirely.
  const smsPrices = Object.entries(plan.sms_prices ?? {});

  return (
    <article className="flex h-full flex-col gap-3 rounded-lg border border-subtle bg-layer-1 p-4 transition-colors hover:bg-layer-1-hover">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <h2 className="text-h5-semibold text-primary">{plan.name}</h2>
          <Badge
            size="xs"
            variant={plan.is_active ? "success" : "neutral"}
            label={plan.is_active ? t("plans.status.active") : t("plans.status.inactive")}
          />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge size="xs" variant="neutral" label={t("plans.access_badge", { level: plan.access_level || "—" })} />
          <Badge size="xs" variant="neutral" label={plan.currency} />
        </div>
        {plan.description && <p className="text-body-sm-regular text-secondary">{plan.description}</p>}
      </div>

      <dl className="grid grid-cols-2 gap-3 rounded-md bg-layer-2 p-3">
        <PlanStat label={t("plans.stat.monthly")} value={formatToman(plan.monthly_price_toman)} />
        <PlanStat label={t("plans.stat.yearly")} value={formatToman(plan.yearly_price_toman)} />
        <PlanStat label={t("plans.stat.per_seat")} value={formatToman(plan.per_seat_price_toman)} />
        <PlanStat
          label={t("plans.stat.seat_range")}
          value={t("plans.stat.seat_range_value", {
            min: formatNumber(plan.min_seats),
            max: formatNumber(plan.max_seats),
          })}
        />
        <div className="col-span-2 flex flex-col gap-0.5 border-t border-subtle pt-2">
          <dt className="text-12 text-tertiary">{t("plans.stat.included")}</dt>
          <dd className="text-body-sm-semibold text-primary">{formatNumber(plan.included_seats)}</dd>
        </div>
      </dl>

      {features.length > 0 ? (
        <div className="flex flex-col gap-1.5">
          <h3 className="text-12 text-tertiary">{t("plans.features_title")}</h3>
          <ul className="flex flex-wrap gap-1.5">
            {features.map((feature) => (
              <li key={feature} className="rounded-full bg-layer-2 px-2 py-1 text-12 text-secondary">
                {feature}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {smsPrices.length > 0 ? (
        <div className="flex flex-col gap-1.5">
          <h3 className="text-12 text-tertiary">{t("plans.sms.card_title")}</h3>
          <ul className="flex flex-wrap gap-1.5">
            {smsPrices.map(([code, price]) => (
              <li key={code} className="rounded-full bg-layer-2 px-2 py-1 text-12 text-secondary">
                {smsName(code)}: {formatToman(price)}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="mt-auto grid grid-cols-3 gap-2">
        <Button
          variant="primary"
          size="sm"
          stretch="full"
          label={t("plans.action.edit")}
          onClick={() => onEdit(plan)}
        />
        <Button
          variant="secondary"
          size="sm"
          stretch="full"
          label={plan.is_active ? t("plans.action.deactivate") : t("plans.action.activate")}
          loading={isPending}
          onClick={() => onToggleActive(plan)}
        />
        <Button
          variant="danger-outline"
          size="sm"
          stretch="full"
          label={t("plans.action.delete")}
          onClick={() => onDelete(plan)}
        />
      </div>
    </article>
  );
}

function PlansSummary({ activeCount, total }: { activeCount: number; total: number }) {
  const { t, formatNumber } = useBillingFormat();
  const stats = [
    { label: t("plans.summary.total"), value: formatNumber(total) },
    { label: t("plans.summary.active"), value: formatNumber(activeCount) },
    { label: t("plans.summary.inactive"), value: formatNumber(Math.max(total - activeCount, 0)) },
  ];

  return (
    <section
      aria-label={t("plans.summary.aria")}
      aria-live="polite"
      role="status"
      className="grid grid-cols-1 gap-3 rounded-lg border border-subtle bg-layer-1 p-4 sm:grid-cols-3"
    >
      {stats.map((stat) => (
        <div key={stat.label} className="flex flex-col gap-0.5">
          <span className="text-12 text-tertiary">{stat.label}</span>
          <span className="text-h5-semibold text-primary">{stat.value}</span>
        </div>
      ))}
    </section>
  );
}

function PlansPlaceholder({ label }: { label: string }) {
  return (
    <>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3" aria-hidden="true">
        {[0, 1, 2].map((index) => (
          <div key={index} className="h-56 animate-pulse rounded-lg border border-subtle bg-layer-1" />
        ))}
      </div>
      <p className="sr-only" role="status">
        {label}
      </p>
    </>
  );
}

export default function BillingPlansPage() {
  const { t } = useBillingFormat();
  const { data, error, isLoading, mutate } = useSWR(BILLING_PLANS, () => BillingService.plans({}));
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [createForm, setCreateForm] = useState<TPlanForm>(emptyForm);
  const [editPlan, setEditPlan] = useState<TBillingPlan | null>(null);
  const [editForm, setEditForm] = useState<TPlanForm>(emptyForm);
  // the flags changed in the open dialog and not saved yet, by code
  const [grantEdits, setGrantEdits] = useState<Record<string, TFeatureFlagGrant>>({});
  const [deletePlan, setDeletePlan] = useState<TBillingPlan | null>(null);
  const [isPending, setIsPending] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  // Fetch feature flags catalogue
  const { data: flagsData } = useSWR(BILLING_FEATURE_FLAGS({}), () => BillingService.featureFlags({}));
  const allFlags = useMemo<TFeatureFlag[]>(() => flagsData?.results ?? [], [flagsData]);

  // Fetch grants for the plan being edited
  const grantsKey = editPlan ? BILLING_PLAN_FEATURE_FLAGS(editPlan.id) : null;
  const { data: grantsData, mutate: mutateGrants } = useSWR(grantsKey, () =>
    BillingService.planFeatureFlags(editPlan!.id)
  );

  const plans = useMemo<TBillingPlan[]>(() => data?.results ?? [], [data]);
  const activeCount = useMemo(() => plans.filter((plan) => plan.is_active).length, [plans]);

  const grants = useMemo<TFeatureFlagGrant[]>(() => {
    if (!grantsData) return [];
    return (
      grantsData.results?.map((g: TPlanFeatureFlag) => ({
        feature_flag_code: g.feature_flag_code,
        is_enabled: g.is_enabled,
        limit_value: g.limit_value,
      })) ?? []
    );
  }, [grantsData]);

  // what the dialog shows: the stored grants with the unsaved changes on top
  const draftGrants = useMemo<TFeatureFlagGrant[]>(
    () =>
      Object.values({ ...Object.fromEntries(grants.map((grant) => [grant.feature_flag_code, grant])), ...grantEdits }),
    [grants, grantEdits]
  );

  const updateGrant = useCallback(
    (flag: TFeatureFlag, patch: Partial<TFeatureFlagGrant>) => {
      setGrantEdits((prev) => {
        const stored = grants.find((grant) => grant.feature_flag_code === flag.code);
        const current = prev[flag.code] ?? stored;
        // with no answer of its own a plan starts from the system default,
        // and typing a limit for it switches the feature on
        const isEnabled =
          patch.is_enabled ?? current?.is_enabled ?? (typeof patch.limit_value === "number" || isOnByDefault(flag));
        const next: TFeatureFlagGrant = {
          ...current,
          ...patch,
          feature_flag_code: flag.code,
          is_enabled: isEnabled,
        };
        // the server refuses a limit on a flag that is not numeric
        if (flag.limit_type !== "number") delete next.limit_value;

        const edits = { ...prev, [flag.code]: next };
        const isUnchanged =
          next.is_enabled === (stored?.is_enabled ?? isOnByDefault(flag)) &&
          (next.limit_value ?? null) === (stored?.limit_value ?? null);
        // a change taken back must not pin the plan to today's system default
        if (isUnchanged) delete edits[flag.code];
        return edits;
      });
    },
    [grants]
  );

  const createValid = useMemo(
    () => createForm.name.trim().length > 0 && createForm.code.trim().length > 0 && createForm.is_active !== null,
    [createForm]
  );

  const closeCreateDialog = useCallback(() => {
    setIsCreateOpen(false);
    setCreateForm(emptyForm());
  }, []);

  const handleCreate = useCallback(async () => {
    try {
      await BillingService.createPlan(toPayload(createForm));
      setToast({
        type: "success",
        title: t("plans.created_title"),
        message: t("plans.created_message", { name: createForm.name }),
      });
      closeCreateDialog();
      mutate();
    } catch (err) {
      setToast({
        type: "error",
        title: t("plans.create_failed_title"),
        message: getErrorMessage(err, t("plans.create_failed")),
      });
    }
  }, [closeCreateDialog, createForm, mutate, t]);

  const handleUpdate = useCallback(async () => {
    if (!editPlan) return;
    setIsPending(true);
    // The code is immutable after creation, so it is always taken from the stored plan.
    try {
      await BillingService.updatePlan(editPlan.id, { ...toPayload(editForm), code: editPlan.code });
      // Only the changed flags are sent, in one request: the backend applies all
      // of them or none, and leaves the ones it was not sent as they are.
      const changed = Object.values(grantEdits);
      if (changed.length > 0) {
        await BillingService.updatePlanFeatureFlags(editPlan.id, changed);
        await mutateGrants();
      }
      setToast({
        type: "success",
        title: t("plans.saved_title"),
        message: t("plans.saved_message", { name: editPlan.name }),
      });
      setEditPlan(null);
      mutate();
    } catch (err) {
      setToast({
        type: "error",
        title: t("plans.save_failed_title"),
        message: getErrorMessage(err, t("plans.save_failed")),
      });
    } finally {
      setIsPending(false);
    }
  }, [editForm, editPlan, grantEdits, mutate, mutateGrants, t]);

  const handleDelete = useCallback(async () => {
    if (!deletePlan) return;
    setIsDeleting(true);
    try {
      await BillingService.deletePlan(deletePlan.id);
      setToast({
        type: "success",
        title: t("plans.deleted_title"),
        message: t("plans.deleted_message", { name: deletePlan.name }),
      });
      setDeletePlan(null);
      mutate();
    } catch (err) {
      setToast({
        type: "error",
        title: t("plans.delete_failed_title"),
        message: getErrorMessage(err, t("plans.delete_failed")),
      });
    } finally {
      setIsDeleting(false);
    }
  }, [deletePlan, mutate, t]);

  const handleToggleActive = useCallback(
    async (plan: TBillingPlan) => {
      setIsPending(true);
      try {
        await BillingService.updatePlan(plan.id, { ...toPayload(toForm(plan)), is_active: !plan.is_active });
        mutate();
      } catch (err) {
        setToast({
          type: "error",
          title: t("plans.toggle_failed_title"),
          message: getErrorMessage(err, t("plans.toggle_failed")),
        });
      } finally {
        setIsPending(false);
      }
    },
    [mutate, t]
  );

  return (
    <BillingRTLFrame
      title={t("plans.title")}
      description={t("plans.description")}
      actions={
        <Button
          variant="primary"
          size="md"
          stretch="auto"
          label={t("plans.add")}
          icon={<Icon icon={AddOutline} />}
          onClick={() => setIsCreateOpen(true)}
        />
      }
    >
      {isLoading && <PlansPlaceholder label={t("plans.loading")} />}

      {!isLoading && error && (
        <div
          role="alert"
          className="rounded-lg border border-subtle bg-layer-1 p-4 text-body-sm-regular text-secondary"
        >
          {getErrorMessage(error, t("plans.load_failed"))}
        </div>
      )}

      {!isLoading && !error && plans.length === 0 && (
        <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed border-subtle px-4 py-10 text-center">
          <h2 className="text-body-sm-semibold text-primary">{t("plans.empty.title")}</h2>
          <p className="max-w-md text-body-sm-regular text-tertiary">{t("plans.empty.description")}</p>
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            label={t("plans.empty.create")}
            icon={<Icon icon={AddOutline} />}
            onClick={() => setIsCreateOpen(true)}
          />
        </div>
      )}

      <TermDiscounts />

      {!isLoading && !error && plans.length > 0 && (
        <>
          <PlansSummary activeCount={activeCount} total={plans.length} />
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {plans.map((plan) => (
              <PlanCard
                key={plan.id}
                plan={plan}
                isPending={isPending}
                onDelete={setDeletePlan}
                onEdit={(target) => {
                  setEditPlan(target);
                  setEditForm(toForm(target));
                  setGrantEdits({});
                }}
                onToggleActive={handleToggleActive}
              />
            ))}
          </div>
        </>
      )}

      <Dialog open={isCreateOpen} onOpenChange={setIsCreateOpen}>
        <DialogContent size="lg">
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>{t("plans.create.title")}</DialogTitle>
                <DialogDescription>{t("plans.create.description")}</DialogDescription>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="flex flex-col gap-4">
                <div className="flex flex-col gap-1">
                  <label className="text-13 text-tertiary" htmlFor="create-plan-code">
                    {t("plans.field.code")}
                  </label>
                  <Input
                    id="create-plan-code"
                    name="code"
                    size="lg"
                    placeholder="pro-monthly"
                    value={createForm.code}
                    onChange={(event) => setCreateForm((prev) => ({ ...prev, code: event.target.value }))}
                  />
                </div>
                <PlanFormFields form={createForm} idPrefix="create" onChange={setCreateForm} />
              </div>
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <Button
              variant="primary"
              size="sm"
              stretch="auto"
              label={t("plans.create.submit")}
              disabled={!createValid}
              onClick={handleCreate}
            />
            <Button
              variant="secondary"
              size="sm"
              stretch="auto"
              label={t("plans.cancel")}
              render={<DialogClose />}
              onClick={closeCreateDialog}
            />
          </DialogActions>
        </DialogContent>
      </Dialog>

      <Dialog
        open={editPlan !== null}
        onOpenChange={(open) => {
          if (!open) setEditPlan(null);
        }}
      >
        <DialogContent size="lg">
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>{t("plans.edit.title")}</DialogTitle>
                <DialogDescription>{t("plans.edit.description")}</DialogDescription>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="flex flex-col gap-4">
                <div className="flex flex-col gap-1">
                  <label className="text-13 text-tertiary" htmlFor="edit-plan-code">
                    {t("plans.field.code")}
                  </label>
                  <Input id="edit-plan-code" size="lg" value={editPlan?.code ?? ""} readOnly disabled />
                  <span className="text-12 text-tertiary">{t("plans.code_locked")}</span>
                </div>
                <PlanFormFields form={editForm} idPrefix="edit" onChange={setEditForm} />
                {editPlan && (
                  <FeatureFlagsSection
                    flags={allFlags}
                    grants={draftGrants}
                    onUpdateGrant={updateGrant}
                    isPending={isPending}
                  />
                )}
              </div>
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <Button
              variant="primary"
              size="sm"
              stretch="auto"
              label={t("plans.edit.save")}
              loading={isPending}
              onClick={handleUpdate}
            />
            <Button
              variant="secondary"
              size="sm"
              stretch="auto"
              label={t("plans.cancel")}
              render={<DialogClose />}
              onClick={() => setEditPlan(null)}
            />
          </DialogActions>
        </DialogContent>
      </Dialog>

      <AlertDialog
        open={deletePlan !== null}
        onOpenChange={(open) => {
          if (!open) setDeletePlan(null);
        }}
      >
        <AlertDialogContent data-prevent-outside-click>
          <AlertDialogBody>
            <AlertDialogHeader>
              <AlertDialogIcon variant="danger" />
              <AlertDialogIntro>
                <AlertDialogTitle>{t("plans.delete.title")}</AlertDialogTitle>
                <AlertDialogDescription>
                  {t("plans.delete.description", { name: deletePlan?.name ?? "" })}
                </AlertDialogDescription>
              </AlertDialogIntro>
            </AlertDialogHeader>
          </AlertDialogBody>
          <AlertDialogActions>
            <Button
              variant="secondary"
              size="sm"
              stretch="auto"
              label={t("plans.cancel")}
              disabled={isDeleting}
              render={<AlertDialogClose />}
              onClick={() => setDeletePlan(null)}
            />
            <Button
              variant="danger"
              size="sm"
              stretch="auto"
              label={t("plans.delete.submit")}
              loading={isDeleting}
              onClick={handleDelete}
            />
          </AlertDialogActions>
        </AlertDialogContent>
      </AlertDialog>
    </BillingRTLFrame>
  );
}
