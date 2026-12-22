/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type {
  TInvoiceStatus,
  TPaymentGatewayAmountUnit,
  TPaymentGatewayCode,
  TPaymentGatewayCredentialKey,
  TPaymentGatewayRoutingStrategy,
  TPaymentTransactionStatus,
} from "@plane/types";
import type { TAdminMessageKey } from "@/i18n/admin-messages";

/*
 * Labels are dictionary keys, not text. Components resolve them with `t(...)` from
 * `useAdminLanguage()`, so the screens follow the language switch.
 */

/* gateways */

export const SUPPORTED_GATEWAY_CODES: TPaymentGatewayCode[] = ["zarinpal", "payping", "zibal", "digipay"];

export type TGatewayCredentialFieldType = "password" | "select" | "text";

export type TGatewayCredentialField = {
  key: TPaymentGatewayCredentialKey;
  labelKey: TAdminMessageKey;
  placeholderKey?: TAdminMessageKey;
  placeholder?: string;
  type: TGatewayCredentialFieldType;
  required: boolean;
  options?: { label: string; value: string }[];
  defaultValue?: string;
};

export const GATEWAY_CREDENTIAL_FIELDS: Record<TPaymentGatewayCode, TGatewayCredentialField[]> = {
  zarinpal: [
    {
      key: "merchant_id",
      labelKey: "billing.field.merchant_id",
      placeholder: "00000000-0000-0000-0000-000000000000",
      type: "text",
      required: true,
    },
  ],
  payping: [
    {
      key: "api_token",
      labelKey: "billing.field.payping_token",
      placeholderKey: "billing.placeholder.payping_token",
      type: "password",
      required: true,
    },
  ],
  zibal: [
    {
      key: "merchant",
      labelKey: "billing.field.merchant_id",
      placeholder: "zibal",
      type: "text",
      required: true,
    },
  ],
  digipay: [
    {
      key: "client_id",
      labelKey: "billing.field.client_id",
      placeholderKey: "billing.placeholder.digipay_client_id",
      type: "text",
      required: true,
    },
    {
      key: "client_secret",
      labelKey: "billing.field.client_secret",
      placeholderKey: "billing.placeholder.digipay_client_secret",
      type: "password",
      required: true,
    },
    {
      key: "username",
      labelKey: "billing.field.username_optional",
      placeholderKey: "billing.placeholder.digipay_username",
      type: "text",
      required: false,
    },
    {
      key: "password",
      labelKey: "billing.field.password_optional",
      placeholderKey: "billing.placeholder.digipay_password",
      type: "password",
      required: false,
    },
    {
      key: "grant_type",
      labelKey: "billing.field.grant_type",
      placeholder: "password",
      type: "select",
      required: false,
      defaultValue: "password",
      options: [
        { label: "password", value: "password" },
        { label: "client_credentials", value: "client_credentials" },
      ],
    },
  ],
};

export const GATEWAY_LABEL_KEYS: Record<TPaymentGatewayCode, TAdminMessageKey> = {
  zarinpal: "billing.gateway.zarinpal",
  payping: "billing.gateway.payping",
  zibal: "billing.gateway.zibal",
  digipay: "billing.gateway.digipay",
};

/** Amount unit each provider expects, mirrored from the backend adapter defaults. */
export const GATEWAY_DEFAULT_AMOUNT_UNIT: Record<TPaymentGatewayCode, TPaymentGatewayAmountUnit> = {
  zarinpal: "rial",
  payping: "toman",
  zibal: "rial",
  digipay: "rial",
};

export const AMOUNT_UNIT_OPTIONS: { labelKey: TAdminMessageKey; value: TPaymentGatewayAmountUnit }[] = [
  { labelKey: "billing.unit.rial", value: "rial" },
  { labelKey: "billing.unit.toman", value: "toman" },
];

export const EXTRA_CONFIG_KEYS = [
  "amount_unit",
  "timeout",
  "min_amount_toman",
  "max_amount_toman",
  "base_url",
  "callback_url",
] as const;

export const EXTRA_CONFIG_LABEL_KEYS: Record<(typeof EXTRA_CONFIG_KEYS)[number], TAdminMessageKey> = {
  amount_unit: "billing.config.amount_unit",
  timeout: "billing.config.timeout",
  min_amount_toman: "billing.config.min_amount",
  max_amount_toman: "billing.config.max_amount",
  base_url: "billing.config.base_url",
  callback_url: "billing.config.callback_url",
};

/* routing */

export const ROUTING_STRATEGIES: {
  descriptionKey: TAdminMessageKey;
  labelKey: TAdminMessageKey;
  value: TPaymentGatewayRoutingStrategy;
}[] = [
  {
    value: "schedule",
    labelKey: "billing.routing.schedule.label",
    descriptionKey: "billing.routing.schedule.description",
  },
  {
    value: "random",
    labelKey: "billing.routing.random.label",
    descriptionKey: "billing.routing.random.description",
  },
  {
    value: "priority",
    labelKey: "billing.routing.priority.label",
    descriptionKey: "billing.routing.priority.description",
  },
];

export const ROUTING_STRATEGY_LABEL_KEYS: Record<TPaymentGatewayRoutingStrategy, TAdminMessageKey> = {
  schedule: "billing.routing.schedule.label",
  random: "billing.routing.random.label",
  priority: "billing.routing.priority.label",
};

export const MIN_HOUR = 0;
export const MAX_HOUR = 24;

/* plans */

export const BILLING_CYCLE_LABEL_KEYS: Record<"monthly" | "yearly", TAdminMessageKey> = {
  monthly: "billing.cycle.monthly",
  yearly: "billing.cycle.yearly",
};

/* invoices */

export const INVOICE_STATUS_LABEL_KEYS: Record<TInvoiceStatus, TAdminMessageKey> = {
  draft: "billing.invoice.draft",
  issued: "billing.invoice.issued",
  paid: "billing.invoice.paid",
  cancelled: "billing.invoice.cancelled",
  expired: "billing.invoice.expired",
  refund: "billing.invoice.refund",
};

export const INVOICE_STATUS_VARIANTS: Record<
  TInvoiceStatus,
  "brand" | "danger" | "info" | "neutral" | "success" | "warning"
> = {
  draft: "neutral",
  issued: "info",
  paid: "success",
  cancelled: "danger",
  expired: "warning",
  refund: "brand",
};

export const INVOICE_STATUSES = Object.keys(INVOICE_STATUS_LABEL_KEYS) as TInvoiceStatus[];

/* transactions */

export const TRANSACTION_STATUS_LABEL_KEYS: Record<TPaymentTransactionStatus, TAdminMessageKey> = {
  pending: "billing.transaction.pending",
  redirected: "billing.transaction.redirected",
  processing: "billing.transaction.processing",
  paid: "billing.transaction.paid",
  failed: "billing.transaction.failed",
  held: "billing.transaction.held",
  unavailable: "billing.transaction.unavailable",
  reversed: "billing.transaction.reversed",
};

export const TRANSACTION_STATUS_VARIANTS: Record<
  TPaymentTransactionStatus,
  "brand" | "danger" | "info" | "neutral" | "success" | "warning"
> = {
  pending: "neutral",
  redirected: "info",
  processing: "info",
  paid: "success",
  failed: "danger",
  held: "warning",
  unavailable: "warning",
  reversed: "brand",
};

export const TRANSACTION_STATUSES = Object.keys(TRANSACTION_STATUS_LABEL_KEYS) as TPaymentTransactionStatus[];

/* sms report */

/**
 * Labels for the notification events the SMS report breaks a workspace's spend down by. The API
 * sends the machine code, because a plan's price table is keyed by it. An event the map does not
 * know falls back to its code on screen rather than disappearing.
 */
export const SMS_EVENT_LABEL_KEYS: Record<string, TAdminMessageKey> = {
  comment: "billing.sms_event.comment",
  issue_completed: "billing.sms_event.issue_completed",
  mention: "billing.sms_event.mention",
  property_change: "billing.sms_event.property_change",
  state_change: "billing.sms_event.state_change",
};

/* pagination */

export const BILLING_PAGE_SIZE_OPTIONS = [10, 20, 50, 100];
