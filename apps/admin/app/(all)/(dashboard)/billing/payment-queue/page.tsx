/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo, useState } from "react";
import useSWR from "swr";
import { BILLING_QUEUED_TRANSACTIONS, BillingService } from "@plane/services";
import type { TQueuedTransaction } from "@plane/types";
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import { Pagination } from "@makeplane/propel/components/pagination";

import { BillingEmptyState, BillingNav, BillingRTLFrame, BillingSection } from "../components/billing-layout";
import { BILLING_PAGE_SIZE_OPTIONS, GATEWAY_LABEL_KEYS } from "../constants";
import { useDebouncedValue } from "../hooks";
import { useBillingFormat } from "../use-billing-format";
import { DEFAULT_BILLING_PER_PAGE, getErrorMessage, pageToCursor } from "../utils";

type TDecision = "release" | "reject" | "retry";

/** The two decisions that move or write off money need a written reason. */
const DECISION_NEEDS_REASON: Record<TDecision, boolean> = { release: true, reject: true, retry: false };

/**
 * One queued payment and the decisions an operator can take on it. The reason is
 * asked for before a money decision is sent: it is what the workspace and the
 * ledger keep as the explanation.
 */
function QueuedRow({ row, onDone }: { row: TQueuedTransaction; onDone: () => void }) {
  const { t, formatNumber, formatToman, formatDateTime } = useBillingFormat();
  const [decision, setDecision] = useState<TDecision | null>(null);
  const [reason, setReason] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const decisionLabels: Record<TDecision, string> = {
    release: t("queue.decision.release"),
    reject: t("queue.decision.reject"),
    retry: t("queue.decision.retry"),
  };
  const gatewayName =
    row.gateway_code in GATEWAY_LABEL_KEYS ? t(GATEWAY_LABEL_KEYS[row.gateway_code]) : row.gateway_code;

  const submit = async (action: TDecision) => {
    if (DECISION_NEEDS_REASON[action] && !reason.trim()) {
      setError(t("queue.reason_required"));
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      if (action === "release") await BillingService.releaseHold(row.id, reason.trim());
      if (action === "reject") await BillingService.rejectHold(row.id, reason.trim());
      if (action === "retry") await BillingService.retryTransaction(row.id);
      setDecision(null);
      setReason("");
      onDone();
    } catch (err) {
      setError(getErrorMessage(err, t("queue.decision_failed")));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <li className="rounded-custom flex flex-col gap-3 border border-subtle p-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge size="xs" variant="warning" label={t("queue.age", { count: formatNumber(row.age_days ?? 0) })} />
        <span className="text-13 text-primary">{row.workspace_name || t("queue.no_workspace")}</span>
        {row.workspace_slug && <span className="font-mono text-12 text-tertiary">{row.workspace_slug}</span>}
        <span className="text-12 text-secondary">
          {gatewayName} • {formatToman(row.amount_toman)}
        </span>
      </div>

      <dl className="grid grid-cols-2 gap-3 text-12 text-secondary md:grid-cols-4">
        <div>
          <dt className="text-tertiary">{t("queue.invoice")}</dt>
          <dd>{row.invoice_number || "—"}</dd>
        </div>
        <div>
          <dt className="text-tertiary">{t("queue.transaction_id")}</dt>
          <dd className="font-mono" dir="ltr">
            {row.gateway_token || "—"}
          </dd>
        </div>
        <div>
          <dt className="text-tertiary">{t("queue.attempts")}</dt>
          <dd>{formatNumber(row.attempts)}</dd>
        </div>
        <div>
          <dt className="text-tertiary">{t("queue.auto_release")}</dt>
          <dd>{formatDateTime(row.auto_release_at)}</dd>
        </div>
      </dl>

      {row.failure_reason && (
        <p className="text-12 text-danger-primary">{t("queue.last_response", { reason: row.failure_reason })}</p>
      )}

      {decision === null ? (
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            stretch="auto"
            variant="secondary"
            label={decisionLabels.retry}
            onClick={() => setDecision("retry")}
          />
          <Button
            size="sm"
            stretch="auto"
            variant="secondary"
            label={decisionLabels.reject}
            onClick={() => setDecision("reject")}
          />
          <Button
            size="sm"
            stretch="auto"
            variant="primary"
            label={decisionLabels.release}
            onClick={() => setDecision("release")}
          />
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          <span className="text-12 text-secondary">{decisionLabels[decision]}</span>
          {DECISION_NEEDS_REASON[decision] && (
            <Input
              size="lg"
              placeholder={t("queue.reason_placeholder")}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              aria-label={t("queue.reason_label")}
            />
          )}
          {error && <p className="text-12 text-danger-primary">{error}</p>}
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              stretch="auto"
              variant="primary"
              label={t("queue.submit")}
              disabled={submitting}
              onClick={() => submit(decision)}
            />
            <Button
              size="sm"
              stretch="auto"
              variant="secondary"
              label={t("queue.cancel")}
              disabled={submitting}
              onClick={() => {
                setDecision(null);
                setReason("");
                setError(null);
              }}
            />
          </div>
        </div>
      )}
    </li>
  );
}

export default function BillingPaymentQueuePage() {
  const { t, formatNumber, paginationLabels } = useBillingFormat();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [perPage, setPerPage] = useState(DEFAULT_BILLING_PER_PAGE);
  const debouncedSearch = useDebouncedValue(search);

  const params = useMemo(
    () => ({
      cursor: pageToCursor(page, perPage),
      per_page: perPage,
      search: debouncedSearch.trim() || undefined,
    }),
    [debouncedSearch, page, perPage]
  );

  const { data, error, isLoading, mutate } = useSWR(BILLING_QUEUED_TRANSACTIONS(params), () =>
    BillingService.queuedTransactions(params)
  );

  const rows = useMemo<TQueuedTransaction[]>(() => data?.results ?? [], [data]);
  const total = data?.total_results ?? 0;
  const pageCount = Math.max(1, data?.total_pages ?? 1);

  return (
    <BillingRTLFrame title={t("queue.title")} description={t("queue.description")}>
      <BillingNav />

      <BillingSection title={t("queue.list_title")}>
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex min-w-56 flex-col gap-1">
            <label className="text-13 text-tertiary" htmlFor="queue-search">
              {t("queue.search")}
            </label>
            <Input
              id="queue-search"
              size="lg"
              placeholder={t("queue.search_placeholder")}
              value={search}
              onChange={(event) => {
                setPage(1);
                setSearch(event.target.value);
              }}
            />
          </div>
          <span className="text-12 text-tertiary">{t("queue.count", { count: formatNumber(total) })}</span>
        </div>

        {isLoading && <BillingEmptyState message={t("queue.loading")} />}
        {!isLoading && error && <BillingEmptyState message={getErrorMessage(error, t("queue.load_failed"))} />}
        {!isLoading && !error && rows.length === 0 && <BillingEmptyState message={t("queue.empty")} />}

        {rows.length > 0 && (
          <ul className="flex flex-col gap-3" role="list">
            {rows.map((row) => (
              <QueuedRow key={row.id} row={row} onDone={() => mutate()} />
            ))}
          </ul>
        )}

        {total > 0 && (
          <Pagination
            page={page}
            pageCount={pageCount}
            onPageChange={setPage}
            labels={paginationLabels}
            pageSize={{
              value: perPage,
              options: BILLING_PAGE_SIZE_OPTIONS,
              onValueChange: (pageSize: number) => {
                setPerPage(pageSize);
                setPage(1);
              },
            }}
          />
        )}
      </BillingSection>
    </BillingRTLFrame>
  );
}
