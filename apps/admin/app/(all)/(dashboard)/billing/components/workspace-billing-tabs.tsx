/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import type { TAdminMessageKey } from "@/i18n/admin-messages";

import { useBillingFormat } from "../use-billing-format";

type TWorkspaceBillingTab = "plan" | "subscription" | "seats" | "wallet";

type TWorkspaceBillingTabsProps = {
  activeTab: TWorkspaceBillingTab;
  onChange: (tab: TWorkspaceBillingTab) => void;
  children?: ReactNode;
};

const TABS: { id: TWorkspaceBillingTab; labelKey: TAdminMessageKey }[] = [
  { id: "plan", labelKey: "ws.plan.title" },
  { id: "subscription", labelKey: "ws.subscription.title" },
  { id: "seats", labelKey: "ws.seats.title" },
  { id: "wallet", labelKey: "ws.wallet.title" },
];

export function WorkspaceBillingTabs({ activeTab, onChange, children }: TWorkspaceBillingTabsProps) {
  const { t } = useBillingFormat();
  return (
    <div className="flex flex-wrap items-center gap-1 border-b border-subtle pb-3">
      {TABS.map((tab) => (
        <button
          key={tab.id}
          type="button"
          aria-current={activeTab === tab.id ? "page" : undefined}
          onClick={() => onChange(tab.id)}
          className={
            "rounded-custom px-3 py-1.5 text-body-sm-regular transition-colors " +
            (activeTab === tab.id
              ? "bg-accent-subtle text-accent-primary"
              : "text-secondary hover:bg-layer-2 hover:text-primary")
          }
        >
          {t(tab.labelKey)}
        </button>
      ))}
      {children}
    </div>
  );
}
