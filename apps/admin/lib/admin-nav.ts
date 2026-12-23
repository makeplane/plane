/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TAdminMessageKey } from "@/i18n/admin-messages";

export type TAdminTab = { href: string; labelKey: TAdminMessageKey };

/** Billing: the revenue reports, the money operations and the payment gateways. */
const BILLING_TABS: TAdminTab[] = [
  { href: "/billing/analytics/", labelKey: "billing.tab.analytics" },
  { href: "/billing/transactions/", labelKey: "billing.tab.transactions" },
  { href: "/billing/payment-queue/", labelKey: "billing.tab.payment_queue" },
  { href: "/billing/sms-report/", labelKey: "billing.tab.sms_report" },
  { href: "/billing/gateways/", labelKey: "billing.tab.gateways" },
  { href: "/billing/routing/", labelKey: "billing.tab.routing" },
];

/** Plans and access: what is sold, who holds it, what each plan switches on and what was refused. */
const PLANS_ACCESS_TABS: TAdminTab[] = [
  { href: "/plans-access/plans/", labelKey: "billing.tab.plans" },
  { href: "/plans-access/workspaces/", labelKey: "billing.tab.workspaces" },
  { href: "/plans-access/feature-flags/", labelKey: "billing.tab.feature_flags" },
  { href: "/plans-access/access-log/", labelKey: "billing.tab.access_log" },
];

const SECTION_TABS: Record<string, TAdminTab[]> = {
  billing: BILLING_TABS,
  "plans-access": PLANS_ACCESS_TABS,
};

const sectionOf = (path: string) => path.split("/")[1] ?? "";

export const isPlansAccessPath = (pathname: string) => sectionOf(pathname) === "plans-access";

/** The tabs of the section on screen; a page outside those sections has none. */
export const tabsFor = (pathname: string): TAdminTab[] => SECTION_TABS[sectionOf(pathname)] ?? [];

/** A main menu item stays current on every page of its section, not only on the page it opens. */
export const isSectionActive = (itemHref: string, pathname: string) => sectionOf(pathname) === sectionOf(itemHref);

/** Where an address that moved now lives: some pages left billing, and a bare section has no page of its own. */
export function movedPath(pathname: string): string {
  const path = pathname.replace(/\/+$/, "");
  if (path === "/billing") return "/billing/analytics/";
  if (path === "/plans-access") return "/plans-access/plans/";
  return `${path.replace(/^\/billing\//, "/plans-access/")}/`;
}
