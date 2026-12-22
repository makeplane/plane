/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { useParams } from "react-router";
import { BillingService, BILLING_ADMIN_WORKSPACE_BILLING } from "@plane/services";
import { Badge } from "@makeplane/propel/components/badge";
import { getErrorMessage } from "../../utils";
import { useBillingFormat } from "../../use-billing-format";

import { BillingEmptyState, BillingNav, BillingRTLFrame, BillingSection } from "../../components/billing-layout";
import { WorkspaceBillingTabs } from "../../components/workspace-billing-tabs";

type TWorkspaceBillingTab = "plan" | "subscription" | "seats" | "wallet";

type TLedgerEntry = {
  id: string;
  type: string;
  description: string;
  amount_toman: number;
  reference: string | null;
  created_at: string;
};

type TLedgerResponse = {
  results: TLedgerEntry[];
  total_results: number;
  total_pages: number;
};

export default function BillingWorkspaceDetailPage() {
  const { t, formatNumber, formatToman, locale } = useBillingFormat();
  const { slug } = useParams<{ slug: string }>();
  const [activeTab, setActiveTab] = useState<TWorkspaceBillingTab>("plan");

  const {
    data: workspaceData,
    error: workspaceError,
    isLoading: isWorkspaceLoading,
  } = useSWR(slug ? BILLING_ADMIN_WORKSPACE_BILLING(slug) : null, () => BillingService.adminWorkspaceBilling(slug!));

  // Ledger uses the existing Phase 1 endpoint
  const {
    data: ledgerData,
    error: ledgerError,
    isLoading: isLedgerLoading,
  } = useSWR<TLedgerResponse>(slug ? `billing-admin-workspace-ledger-${slug}` : null, () =>
    BillingService.get(`/api/billing/admin/workspaces/${slug!}/wallet/ledger/`).then((response) => response.data)
  );

  const workspace = workspaceData;
  const ledger = ledgerData;

  const formatDate = (value: string | null | undefined) => (value ? new Date(value).toLocaleDateString(locale) : "—");

  if (isWorkspaceLoading) {
    return (
      <BillingRTLFrame title={t("ws.loading_title")} description={t("ws.loading_description")}>
        <BillingNav />
        <BillingEmptyState message={t("ws.loading")} />
      </BillingRTLFrame>
    );
  }

  if (workspaceError || !workspace) {
    return (
      <BillingRTLFrame title={t("ws.error_title")} description={t("ws.error_description")}>
        <BillingNav />
        <BillingEmptyState message={getErrorMessage(workspaceError, t("ws.not_found"))} />
      </BillingRTLFrame>
    );
  }

  return (
    <BillingRTLFrame title={workspace.name} description={workspace.slug}>
      <BillingNav />

      <WorkspaceBillingTabs activeTab={activeTab} onChange={setActiveTab} />

      {activeTab === "plan" && (
        <BillingSection title={t("ws.plan.title")}>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-3">
            <div className="flex flex-col gap-0.5">
              <span className="text-12 text-tertiary">{t("ws.plan.name")}</span>
              {workspace.plan_name ? (
                <span className="text-13 text-primary">{workspace.plan_name}</span>
              ) : (
                <span className="text-13 text-tertiary">—</span>
              )}
            </div>
            <div className="flex flex-col gap-0.5">
              <span className="text-12 text-tertiary">{t("ws.plan.code")}</span>
              {workspace.plan_code ? (
                <Badge size="xs" variant="neutral" label={workspace.plan_code} />
              ) : (
                <span className="text-13 text-tertiary">—</span>
              )}
            </div>
            <div className="flex flex-col gap-0.5">
              <span className="text-12 text-tertiary">{t("ws.sub.status")}</span>
              {workspace.subscription_status ? (
                <Badge size="xs" variant="neutral" label={workspace.subscription_status} />
              ) : (
                <span className="text-13 text-tertiary">—</span>
              )}
            </div>
            <div className="flex flex-col gap-0.5">
              <span className="text-12 text-tertiary">{t("ws.sub.start")}</span>
              <span className="text-13 text-secondary">{formatDate(workspace.starts_at)}</span>
            </div>
            <div className="flex flex-col gap-0.5">
              <span className="text-12 text-tertiary">{t("ws.sub.end")}</span>
              <span className="text-13 text-secondary">{formatDate(workspace.ends_at)}</span>
            </div>
            <div className="flex flex-col gap-0.5">
              <span className="text-12 text-tertiary">{t("ws.sub.proration")}</span>
              {workspace.proration_mode ? (
                <Badge size="xs" variant="neutral" label={workspace.proration_mode} />
              ) : (
                <span className="text-13 text-tertiary">—</span>
              )}
            </div>
          </div>
        </BillingSection>
      )}

      {activeTab === "subscription" && (
        <BillingSection title={t("ws.subscription.title")}>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-3">
            <div className="flex flex-col gap-0.5">
              <span className="text-12 text-tertiary">{t("ws.sub.status")}</span>
              {workspace.subscription_status ? (
                <Badge size="xs" variant="neutral" label={workspace.subscription_status} />
              ) : (
                <span className="text-13 text-tertiary">—</span>
              )}
            </div>
            <div className="flex flex-col gap-0.5">
              <span className="text-12 text-tertiary">{t("ws.sub.start")}</span>
              <span className="text-13 text-secondary">{formatDate(workspace.starts_at)}</span>
            </div>
            <div className="flex flex-col gap-0.5">
              <span className="text-12 text-tertiary">{t("ws.sub.end")}</span>
              <span className="text-13 text-secondary">{formatDate(workspace.ends_at)}</span>
            </div>
            <div className="flex flex-col gap-0.5">
              <span className="text-12 text-tertiary">{t("ws.sub.renew_lock")}</span>
              <span className="text-13 text-secondary">
                {workspace.renew_lock_days !== null && workspace.renew_lock_days !== undefined
                  ? formatNumber(workspace.renew_lock_days)
                  : "—"}
              </span>
            </div>
            <div className="flex flex-col gap-0.5">
              <span className="text-12 text-tertiary">{t("ws.sub.proration")}</span>
              {workspace.proration_mode ? (
                <Badge size="xs" variant="neutral" label={workspace.proration_mode} />
              ) : (
                <span className="text-13 text-tertiary">—</span>
              )}
            </div>
          </div>
        </BillingSection>
      )}

      {activeTab === "seats" && (
        <BillingSection title={t("ws.seats.title")}>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-3">
            <div className="flex flex-col gap-0.5">
              <span className="text-12 text-tertiary">{t("ws.seats.count")}</span>
              <span className="text-13 text-secondary">{formatNumber(workspace.seats)}</span>
            </div>
            <div className="flex flex-col gap-0.5">
              <span className="text-12 text-tertiary">{t("ws.seats.active_members")}</span>
              <span className="text-13 text-secondary">{formatNumber(workspace.active_members)}</span>
            </div>
            <div className="flex flex-col gap-0.5">
              <span className="text-12 text-tertiary">{t("ws.wallet.hold")}</span>
              <span className="text-13 text-secondary">{formatToman(workspace.hold_balance_toman)}</span>
            </div>
          </div>
        </BillingSection>
      )}

      {activeTab === "wallet" && (
        <>
          <div className="rounded-custom border border-warning-subtle bg-warning-subtle px-4 py-3 text-13 text-warning-primary">
            {t("ws.wallet.notice")}
          </div>
          <BillingSection title={t("ws.wallet.title")}>
            {isLedgerLoading && <BillingEmptyState message={t("ws.wallet.ledger_loading")} />}
            {!isLedgerLoading && ledgerError && (
              <BillingEmptyState message={getErrorMessage(ledgerError, t("ws.wallet.ledger_failed"))} />
            )}
            {!isLedgerLoading && !ledgerError && ledger && (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-3">
                <div className="flex flex-col gap-0.5">
                  <span className="text-12 text-tertiary">{t("ws.wallet.balance")}</span>
                  <span className="text-13 text-primary">{formatToman(workspace.balance_toman)}</span>
                </div>
                <div className="flex flex-col gap-0.5">
                  <span className="text-12 text-tertiary">{t("ws.wallet.hold")}</span>
                  <span className="text-13 text-secondary">{formatToman(workspace.hold_balance_toman)}</span>
                </div>
                <div className="flex flex-col gap-0.5">
                  <span className="text-12 text-tertiary">{t("ws.wallet.available")}</span>
                  <span className="text-success text-13">
                    {formatToman(workspace.balance_toman - workspace.hold_balance_toman)}
                  </span>
                </div>
              </div>
            )}
            {!isLedgerLoading && !ledgerError && !ledger && <BillingEmptyState message={t("ws.wallet.ledger_empty")} />}
            {ledger && (
              <div className="mt-4">
                <span className="text-11 text-tertiary">{t("ws.wallet.recent")}</span>
                <ul className="mt-2 flex flex-col gap-2" role="list">
                  {ledger.results.slice(0, 10).map((entry: any) => (
                    <li key={entry.id} className="rounded-custom flex flex-col gap-1 border border-subtle p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-13 text-primary">{entry.description}</span>
                        <Badge
                          size="xs"
                          variant={entry.amount_toman >= 0 ? "success" : "danger"}
                          label={formatToman(entry.amount_toman)}
                        />
                      </div>
                      <div className="flex flex-wrap items-center gap-2 text-12 text-tertiary">
                        <span>{entry.type}</span>
                        <span>{new Date(entry.created_at).toLocaleString(locale)}</span>
                        {entry.reference && <span>{t("ws.wallet.reference", { value: entry.reference })}</span>}
                      </div>
                    </li>
                  ))}
                </ul>
                {ledger.results.length > 10 && (
                  <p className="mt-2 text-12 text-tertiary">
                    {t("ws.wallet.more", { count: formatNumber(ledger.results.length - 10) })}
                  </p>
                )}
              </div>
            )}
          </BillingSection>
        </>
      )}
    </BillingRTLFrame>
  );
}
