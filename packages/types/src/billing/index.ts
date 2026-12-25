/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TPaginatedResponse } from "../pagination";

/* payment gateways */

export type TPaymentGatewayCode = "digipay" | "payping" | "zarinpal" | "zibal";

export type TPaymentGatewayAmountUnit = "rial" | "toman";

export type TPaymentGatewayCredentialKey =
  | "api_token"
  | "client_id"
  | "client_secret"
  | "grant_type"
  | "merchant"
  | "merchant_id"
  | "password"
  | "username";

export type TPaymentGatewayCredentials = Partial<Record<TPaymentGatewayCredentialKey, string>>;

/**
 * Free form per gateway overrides. Unknown keys are preserved because the backend stores
 * the payload as a plain JSON blob.
 */
export type TPaymentGatewayExtraConfig = {
  amount_unit?: TPaymentGatewayAmountUnit;
  base_url?: string;
  callback_url?: string;
  max_amount_toman?: number;
  min_amount_toman?: number;
  timeout?: number;
  [key: string]: unknown;
};

export type TPaymentGateway = {
  created_at: string;
  extra_config: TPaymentGatewayExtraConfig;
  id: string;
  is_enabled: boolean;
  is_sandbox: boolean;
  last_error_at: string | null;
  last_error_message: string;
  priority: number;
  /** Masked on read, write only on create/update. */
  credentials: TPaymentGatewayCredentials;
  code: TPaymentGatewayCode;
  title: string;
  updated_at: string;
};

export type TPaymentGatewayPayload = {
  code: TPaymentGatewayCode;
  credentials?: TPaymentGatewayCredentials;
  extra_config: TPaymentGatewayExtraConfig;
  is_enabled: boolean;
  is_sandbox: boolean;
  priority: number;
  title: string;
};

/** Every field is optional on update so a partial form never wipes unrelated settings. */
export type TPaymentGatewayUpdate = Partial<TPaymentGatewayPayload>;

/* gateway routing */

export type TPaymentGatewayRoutingStrategy = "priority" | "random" | "schedule";

export type TPaymentGatewayScheduleEntry = {
  end_hour: number;
  gateway_code: TPaymentGatewayCode;
  start_hour: number;
};

export type TPaymentGatewayRoutingConfig = {
  cooldown_seconds: number;
  id: string;
  last_selected_code: string;
  last_selected_reason: string;
  max_attempts_per_gateway: number;
  priority_order: TPaymentGatewayCode[];
  schedule_entries: TPaymentGatewayScheduleEntry[];
  strategy: TPaymentGatewayRoutingStrategy;
  updated_at: string;
  weights: Partial<Record<TPaymentGatewayCode, number>>;
};

export type TPaymentGatewayRoutingConfigPayload = {
  cooldown_seconds: number;
  max_attempts_per_gateway: number;
  priority_order: TPaymentGatewayCode[];
  schedule_entries: TPaymentGatewayScheduleEntry[];
  strategy: TPaymentGatewayRoutingStrategy;
  weights: Partial<Record<TPaymentGatewayCode, number>>;
};

/* plans */

/** How an upgrade in the middle of a paid cycle treats the unused remainder. */
export type TBillingProrationMode = "credit_remaining" | "no_extension";

export type TBillingPlan = {
  access_level: string;
  code: string;
  created_at: string;
  currency: string;
  description: string;
  features: string[];
  id: string;
  included_seats: number;
  is_active: boolean;
  max_seats: number;
  min_seats: number;
  monthly_price_toman: number;
  name: string;
  per_seat_price_toman: number;
  proration_mode: TBillingProrationMode;
  renew_lock_days: number;
  /** Event code to price in Toman, kept opaque here. The backend stores it as a JSON blob. */
  sms_prices: Record<string, number>;
  sort_order: number;
  updated_at: string;
  yearly_price_toman: number;
};

/**
 * A create/update payload for a plan.
 *
 * The three policy fields are optional because the backend supplies defaults for
 * them (``credit_remaining``, ``0`` and ``{}``). Deriving this as a bare
 * ``Omit`` of ``TBillingPlan`` would make every existing caller -- including the
 * plan form, which does not yet send them -- fail to compile for fields it has
 * no reason to send.
 */
export type TBillingPlanPayload = Omit<
  TBillingPlan,
  "created_at" | "id" | "updated_at" | "proration_mode" | "renew_lock_days" | "sms_prices"
> &
  Partial<Pick<TBillingPlan, "proration_mode" | "renew_lock_days" | "sms_prices">>;

/* public checkout (web app) */

/**
 * Projection of an active plan exposed to the workspace user by GET /api/billing/plans/.
 * The instance admin owns every value, so the checkout renders whatever is configured and never
 * falls back to a plan that is hardcoded in the browser.
 */
/** One number of months a plan can be bought for, and what it takes off the price. */
export type TPlanTerm = {
  discount_percent: number;
  months: number;
};

/** The percentages the instance admin sets; the list of terms itself is fixed. */
export type TBillingTerms = {
  terms: TPlanTerm[];
};

export type TPublicPlan = {
  access_level: string;
  code: string;
  currency: string;
  description: string;
  features: string[];
  included_seats: number;
  max_seats: number;
  min_seats: number;
  monthly_price_toman: number;
  name: string;
  per_seat_price_toman: number;
  /** One extra seat for a year, worked out by the server from the monthly seat price. */
  per_seat_price_yearly_toman: number;
  /** The terms this plan is sold for, shortest first. */
  terms: TPlanTerm[];
  yearly_price_toman: number;
};

export type TPublicPlanListResponse = {
  results: TPublicPlan[];
  total_results: number;
};

/** One feature flag as each plan on sale grants it. */
export type TPlanComparisonRow = {
  category: string;
  code: string;
  description: string;
  name: string;
  unit_label: string;
  /** Keyed by plan code. A null limit on an enabled feature means there is none. */
  values: Record<string, { enabled: boolean; limit: number | null }>;
};

/** What a visitor who has not signed in may see: the plans on sale and how they differ. */
export type TPublicPricing = {
  comparison: TPlanComparisonRow[];
  plans: TPublicPlan[];
};

export type TPlanQuoteParams = {
  months: number;
  seats: number;
  /** Prices the order against what the workspace has already paid for. */
  workspace_slug?: string;
};

/** What a purchase does to the paid period. */
export type TBillingPurchaseKind = "new" | "renewal" | "seat_addon" | "plan_change" | "scheduled_change";

/**
 * Server side pricing of a plan. The checkout displays these numbers verbatim: the same
 * Plan.calculate_subtotal() that invoices the order computes the quote, so the shown total and the
 * charged total cannot drift apart.
 */
export type TPlanQuote = {
  /** Seats this price adds to the running period. */
  added_seats: number;
  base_price_toman: number;
  credit_applied_toman: number;
  currency: string;
  cycle: TBillingCycle;
  extra_seats: number;
  extra_seats_total_toman: number;
  /** The term's price before its discount, and what that discount takes off. */
  gross_total_toman: number;
  term_discount_toman: number;
  discount_percent: number;
  months: number;
  included_seats: number;
  /** The running period changes plan now and keeps its end date; only the difference is charged. */
  keeps_end_date: boolean;
  max_seats: number;
  min_seats: number;
  /** When the paid period ends after this purchase. */
  new_ends_at: string | null;
  per_seat_price_toman: number;
  plan_code: string;
  plan_name: string;
  purchase_kind: TBillingPurchaseKind;
  /** What the added seats cost for the time left in the running period. */
  seat_topup_toman: number;
  seats: number;
  /** Set when the purchase waits for the paid period to end. */
  starts_at: string | null;
  subtotal_toman: number;
  total_toman: number;
};

export type TPaymentOrderCreatePayload = {
  months: number;
  mobile?: string;
  plan_code: string;
  seats: number;
  /**
   * The workspace the plan is bought for. Optional so an order raised outside a workspace
   * keeps behaving like before and lands on the owner level subscription.
   */
  workspace_slug?: string;
};

/* workspace entitlement */

export type TBillingWorkspaceFeatureFlag = {
  category: string;
  code: string;
  description: string;
  /** The plan grants this capability, so an admin may switch it on. */
  has_access: boolean;
  is_enabled: boolean;
  /** A publicly documented capability, so it may be listed even without a plan grant. */
  is_public: boolean;
  name: string;
};

export type TBillingWorkspaceFeatureFlagListResponse = {
  results: TBillingWorkspaceFeatureFlag[];
};

export type TBillingWorkspaceFeatureFlagMutationResponse = {
  code: string;
  /** Only the enable endpoint reports access; a disable never needs it. */
  has_access?: boolean;
  is_enabled: boolean;
};

export type TBillingWorkspacePlan = {
  access_level: string;
  code: string;
  description: string;
  is_free: boolean;
  name: string;
};

export type TBillingWorkspaceRef = {
  id: string;
  name: string;
  slug: string;
};

export type TBillingWorkspaceEntitlement = {
  /** Whether the signed in user may change the plan: a workspace admin or a project manager. */
  can_change_plan: boolean;
  feature_flags: TBillingWorkspaceFeatureFlag[];
  /** Null when no plan could be resolved at all, which also means an unlimited seat budget. */
  plan: TBillingWorkspacePlan | null;
  /** A plan already paid for that begins when the running period ends. */
  scheduled_plan: { code: string; name: string; seats: number; starts_at: string } | null;
  /** Null means unlimited, never zero. */
  seat_limit: number | null;
  seats_remaining: number | null;
  seats_used: number;
  /** End of the paid period that sets the plan, or null when there is none to end. */
  subscription_ends_at: string | null;
  /** The term the running period was bought for, or null without one. */
  subscription_months: number | null;
  workspace: TBillingWorkspaceRef;
};

/** Result of POST …/billing/free-plan/. `effective_at` is when the free plan takes over. */
export type TBillingFreePlanResult = {
  status: "scheduled" | "already_free";
  effective_at: string | null;
};

/**
 * Result of POST /api/billing/orders/. `gateway_code` is the gateway the routing engine picked,
 * so the checkout can name it before leaving the app, and `result_url` is the in app screen the
 * gateway callback redirects back to.
 */
export type TPaymentOrderCreateResponse = {
  amount_toman: number;
  gateway_code: TPaymentGatewayCode;
  invoice_number: string;
  invoice_status: TInvoiceStatus;
  redirect_url: string;
  result_url: string;
  transaction_id: string;
};

/**
 * Owner scoped view of one payment transaction, returned by GET /api/billing/orders/<id>/.
 * It intentionally omits the raw callback/verify payloads and the gateway identifiers so the
 * polled result screen can never leak provider internals to the payer.
 */
export type TUserPaymentTransaction = {
  amount_toman: number;
  attempts: number;
  created_at: string;
  cycle: TBillingCycle | null;
  failure_reason: string;
  months: number | null;
  gateway_code: TPaymentGatewayCode;
  id: string;
  invoice_number: string;
  paid_at: string | null;
  plan_code: string | null;
  plan_name: string | null;
  seats: number | null;
  status: TPaymentTransactionStatus;
  updated_at: string;
  verified_at: string | null;
  /** The workspace the order was raised for, or null for an order without one. */
  workspace_slug: string | null;
};

/* invoices */

export type TBillingCycle = "monthly" | "yearly";

export type TInvoiceStatus = "cancelled" | "draft" | "expired" | "issued" | "paid" | "refund";

export type TBillingUserDetail = {
  display_name: string;
  email: string;
  id: string;
};

export type TInvoice = {
  created_at: string;
  cycle: TBillingCycle;
  months: number;
  term_discount_percent: number;
  discount_toman: number;
  due_at: string | null;
  id: string;
  issued_at: string | null;
  metadata: Record<string, unknown>;
  notes: string;
  number: string;
  paid_at: string | null;
  plan: string;
  plan_code: string;
  seats: number;
  status: TInvoiceStatus;
  subtotal_toman: number;
  total_toman: number;
  updated_at: string;
  user: string;
  user_detail: TBillingUserDetail;
};

export type TInvoiceDetail = TInvoice & {
  transactions: TPaymentTransaction[];
};

/* payment transactions */

export type TPaymentTransactionStatus =
  | "failed"
  | "held"
  | "paid"
  | "pending"
  | "processing"
  | "redirected"
  | "reversed"
  | "unavailable";

export type TPaymentTransaction = {
  amount_toman: number;
  attempts: number;
  callback_payload: Record<string, unknown>;
  created_at: string;
  failure_reason: string;
  gateway_amount: number | null;
  gateway_code: TPaymentGatewayCode;
  gateway_fee: number | null;
  gateway_ref_id: string;
  gateway_token: string;
  id: string;
  invoice: string | null;
  invoice_number: string;
  meta: Record<string, unknown>;
  paid_at: string | null;
  status: TPaymentTransactionStatus;
  updated_at: string;
  user: string;
  user_detail: TBillingUserDetail;
  verified_at: string | null;
  verify_payload: Record<string, unknown>;
};

/* list envelopes */

export type TBillingPaginatedResponse<T> = TPaginatedResponse<T>;

export type TPaymentGatewayListResponse = TPaginatedResponse<TPaymentGateway[]>;
export type TBillingPlanListResponse = TPaginatedResponse<TBillingPlan[]>;
export type TInvoiceListResponse = TPaginatedResponse<TInvoice[]>;
export type TPaymentTransactionListResponse = TPaginatedResponse<TPaymentTransaction[]>;

/** A payment waiting in the ambiguous queue, with what the admin decision needs. */
export type TQueuedTransaction = TPaymentTransaction & {
  age_days: number | null;
  auto_release_at: string | null;
  held_at: string | null;
  workspace_name: string | null;
  workspace_slug: string | null;
};

export type TQueuedTransactionListResponse = TPaginatedResponse<TQueuedTransaction[]>;

/* feature flag catalogue */

/**
 * A flag's shape decides what the plan form renders for it: a switch, a number
 * with a unit, or "unlimited" with no control at all. One global limit number
 * across all flags does not work, because "5 charts" and "10 projects" are not
 * the same constraint.
 */
export type TBillingLimitType = "boolean" | "number" | "unlimited";

/** One row of the instance wide capability catalogue. */
export type TFeatureFlag = {
  category: string;
  code: string;
  created_at: string;
  description: string;
  id: string;
  is_active: boolean;
  is_public: boolean;
  limit_type: TBillingLimitType;
  name: string;
  unit_label: string;
  updated_at: string;
};

/**
 * A plan's grant of one capability. `limit_type` and `unit_label` are read only
 * projections of the flag's own fields, denormalised onto the grant so the plan
 * form can render every row without a second lookup.
 */
export type TPlanFeatureFlag = {
  config: Record<string, unknown>;
  created_at: string;
  feature_flag: string;
  feature_flag_code: string;
  feature_flag_name: string;
  id: string;
  is_enabled: boolean;
  /** Present only for a flag whose limit_type is "number". */
  limit_value: number | null;
  limit_type: TBillingLimitType;
  unit_label: string;
  updated_at: string;
};

/* admin workspace billing */

/**
 * One row of the admin workspace list. Read-only: the list is a triage view,
 * not a write surface.
 */
export type TAdminWorkspaceSummary = {
  balance_toman: number;
  id: string;
  name: string;
  plan_code: string | null;
  seats: number;
  slug: string;
};

/**
 * The admin detail page. Carries the wallet balance, so the backend writes an
 * access-log row for every read of this payload.
 */
export type TAdminWorkspaceBilling = {
  active_members: number;
  balance_toman: number;
  ends_at: string | null;
  hold_balance_toman: number;
  id: string;
  name: string;
  plan_code: string | null;
  plan_name: string | null;
  proration_mode: TBillingProrationMode | null;
  renew_lock_days: number | null;
  seats: number;
  slug: string;
  starts_at: string | null;
  subscription_status: string | null;
};

/** One grant as the plan form sends it: named by code, so the screen never needs the pk. */
export type TPlanFeatureFlagGrantInput = {
  feature_flag_code: string;
  is_enabled: boolean;
  limit_value?: number | null;
};

/**
 * The answer to saving the plan form. It carries the stored set in the order the
 * payload named it, so the screen re-renders exactly what the backend holds
 * instead of what it hoped it held.
 */
export type TPlanFeatureFlagSaveResponse = {
  grants: TPlanFeatureFlag[];
};

/**
 * One entry of the operator audit trail: an instance admin read a tenant's money.
 * `viewer_email` and `viewer_name` are null when the admin who looked has since
 * been deleted -- the row outlives the account on purpose, so the page has to
 * render an unattributed read rather than assume a name is there.
 */
export type TBillingAccessLogRow = {
  created_at: string;
  id: string;
  ip_address: string;
  user_agent: string;
  view: TBillingAccessLogView;
  /** Persian label for `view`, taken from the model's own choices. */
  view_label: string;
  viewer_email: string | null;
  viewer_name: string | null;
  workspace_name: string | null;
  workspace_slug: string | null;
};

/** The two reads the audit trail records. */
export type TBillingAccessLogView = "wallet" | "ledger";

/**
 * One event code's slice of a workspace's SMS spend. `snapshotted_toman` is what
 * the messages cost at the time they were sent and `current_rate_toman` is what
 * the plan charges for that event today. The two are shown together because
 * after any price change they differ, and only the snapshot describes money
 * already spent.
 */
export type TBillingSmsReportEvent = {
  count: number;
  current_rate_toman: number;
  event: string;
  snapshotted_toman: number;
};

/**
 * One workspace's SMS spend next to what it was delivered for. The event code is
 * a machine value; the Persian label lives in the admin app's constants, beside
 * every other label it renders.
 *
 * `unexplained_toman` is the wallet's charge minus what the delivery rows
 * account for. Anything other than zero is a discrepancy: a positive value is
 * money taken with no delivery row to show for it, which is exactly what the
 * charge-before-send order can leave behind when the process dies in between.
 */
export type TBillingSmsReportRow = {
  charged_toman: number;
  delivered_toman: number;
  events: TBillingSmsReportEvent[];
  failed_count: number;
  lost_toman: number;
  pending_count: number;
  plan_code: string | null;
  refused_toman: number;
  sent_count: number;
  skipped_count: number;
  unexplained_toman: number;
  workspace_id: string;
  workspace_name: string;
  workspace_slug: string;
};

/** The admin list endpoints return the same envelope as every other list. */
export type TAdminWorkspaceListResponse = TPaginatedResponse<TAdminWorkspaceSummary[]>;
export type TBillingSmsReportListResponse = TPaginatedResponse<TBillingSmsReportRow[]>;
export type TFeatureFlagListResponse = TPaginatedResponse<TFeatureFlag[]>;
export type TPlanFeatureFlagListResponse = TPaginatedResponse<TPlanFeatureFlag[]>;
export type TBillingAccessLogListResponse = TPaginatedResponse<TBillingAccessLogRow[]>;

/* billing analytics */

export type TBillingAnalyticsSummary = {
  total_revenue_toman: number;
  mrr_toman: number;
  active_subscriptions: number;
  total_transactions: number;
  paid_transactions: number;
  success_rate: number;
};

export type TBillingMonthlyTrend = {
  date: string;
  label: string;
  revenue: number;
  count: number;
};

export type TBillingPlanDistribution = {
  key: string;
  name: string;
  count: number;
  revenue_toman: number;
  color: string;
};

export type TBillingGatewayDistribution = {
  key: string;
  name: string;
  count: number;
  paid_count: number;
  revenue_toman: number;
  color: string;
};

export type TBillingStatusDistribution = {
  status: string;
  label: string;
  count: number;
};

/** The fixed ranges of the revenue chart. */
export type TBillingRevenueRange = "week" | "month" | "3m" | "6m";

/** Either a fixed range or a `from`/`to` pair of `YYYY-MM-DD` days. */
export type TBillingAnalyticsParams = {
  range?: TBillingRevenueRange;
  from?: string;
  to?: string;
};

export type TBillingAnalyticsResponse = {
  summary: TBillingAnalyticsSummary;
  /** One point per day or per Persian month, as `trend_unit` says. */
  monthly_trend: TBillingMonthlyTrend[];
  trend_unit: "day" | "month";
  plan_distribution: TBillingPlanDistribution[];
  gateway_distribution: TBillingGatewayDistribution[];
  status_distribution: TBillingStatusDistribution[];
};

/**
 * The role access matrix (role-access-control design). Role values follow the backend ROLE enum:
 * 20 admin, 18 manager, 15 member, 5 guest. The capability codes are the dotted codes of the spec.
 */
export type TAccessRole = 20 | 18 | 15 | 5;

export type TAccessCapability =
  | "work_item.delete"
  | "work_item.cancel_estimate"
  | "work_item.rename"
  | "intake.decide"
  | "intake.withdraw_own"
  | "time_log.edit_others"
  | "project.create"
  | "workspace.invite"
  | "workspace.theme.manage"
  | "page.delete"
  | "cycle.delete"
  | "module.delete"
  | "work_item.archive"
  | "page.create"
  | "label.manage"
  | "state.manage"
  | "estimate.manage"
  | "project.members.manage"
  | "team.manage"
  | "ai.quota.manage"
  | "data.export";

/** One cell of the instance ceiling (god mode). `allowed` is the value in effect. */
export type TInstanceAccessPolicyRow = {
  capability: TAccessCapability;
  role: TAccessRole;
  allowed: boolean;
  stored: boolean;
};

export type TInstanceAccessPolicyResponse = {
  rows: TInstanceAccessPolicyRow[];
};

/**
 * One cell of a workspace's restriction. `allowed` is the workspace's own value (true when no row is
 * stored); `ceiling` is what the instance allows. The value in effect is `allowed && ceiling`.
 */
export type TWorkspaceAccessPolicyRow = {
  capability: TAccessCapability;
  role: TAccessRole;
  allowed: boolean;
  ceiling: boolean;
  stored: boolean;
};

export type TWorkspaceAccessPolicyResponse = {
  enabled: boolean;
  rows: TWorkspaceAccessPolicyRow[];
};

/** The caller's workspace-level capabilities after the ceiling and the restriction. */
export type TEffectiveAccessResponse = {
  /** False while the role access matrix is off: the app then keeps its own role checks. */
  enabled: boolean;
  /** Only on a project answer: some rules are read only while the plan has the manager role. */
  manager_role_enabled?: boolean;
  capabilities: Record<TAccessCapability, boolean>;
};

/** One row sent to a PUT of the access matrix. */
export type TAccessPolicyRowPayload = {
  capability: TAccessCapability;
  role: TAccessRole;
  allowed: boolean;
};
