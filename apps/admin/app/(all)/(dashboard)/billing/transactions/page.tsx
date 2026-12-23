/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useMemo, useState } from "react";
import useSWR from "swr";
import { BILLING_INVOICES, BILLING_TRANSACTIONS, BillingService } from "@plane/services";
import type {
  TBillingCycle,
  TInvoice,
  TInvoiceStatus,
  TPaymentGatewayCode,
  TPaymentTransaction,
  TPaymentTransactionStatus,
} from "@plane/types";
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import { Pagination } from "@makeplane/propel/components/pagination";
import { Select, SelectContent, SelectItem, SelectList, SelectTrigger } from "@makeplane/propel/components/select";

import { BillingEmptyState, BillingRTLFrame } from "../components/billing-layout";
import { useDebouncedValue } from "../hooks";
import { useBillingFormat } from "../use-billing-format";
import {
  BILLING_CYCLE_LABEL_KEYS,
  BILLING_PAGE_SIZE_OPTIONS,
  GATEWAY_LABEL_KEYS,
  INVOICE_STATUS_LABEL_KEYS,
  INVOICE_STATUS_VARIANTS,
  SUPPORTED_GATEWAY_CODES,
  TRANSACTION_STATUS_LABEL_KEYS,
  TRANSACTION_STATUS_VARIANTS,
} from "../constants";
import { Download } from "lucide-react";
import {
  DEFAULT_BILLING_PER_PAGE,
  downloadCsv,
  getErrorMessage,
  makeBillingCursor,
  pageToCursor,
  type TCsvColumn,
} from "../utils";

type TTab = "invoices" | "transactions";

/** Keys the gateway echoes back that carry a machine readable code or state. */
const GATEWAY_CODE_KEYS = [
  "authority",
  "code",
  "error",
  "error_code",
  "message",
  "paymentCode",
  "payment_code",
  "refId",
  "result",
  "state",
  "status",
  "trackId",
];

/**
 * Walks a gateway payload and collects the code like fields it carries. The adapter normalises
 * these into the unified status, so the raw values are what makes a failure diagnosable.
 */
const collectGatewayCodes = (payload: unknown, prefix = ""): string[] => {
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) return [];
  return Object.entries(payload as Record<string, unknown>).flatMap(([key, value]) => {
    if (value && typeof value === "object") return collectGatewayCodes(value, `${prefix}${key}.`);
    const matches = GATEWAY_CODE_KEYS.some((candidate) => candidate.toLowerCase() === key.toLowerCase());
    if (!matches || value === null || value === undefined || value === "") return [];
    return [`${prefix}${key}: ${String(value)}`];
  });
};

function JsonBlock({ label, payload }: { label: string; payload: Record<string, unknown> | undefined }) {
  if (!payload || !Object.keys(payload).length) return null;
  return (
    <div className="flex flex-col gap-1">
      <span className="text-11 text-tertiary">{label}</span>
      <pre
        className="rounded-custom max-h-48 overflow-auto bg-layer-2 p-2 text-11 text-secondary"
        dir="ltr"
        data-testid={`payload-${label}`}
      >
        {JSON.stringify(payload, null, 2)}
      </pre>
    </div>
  );
}

function TransactionDetails({ transaction }: { transaction: TPaymentTransaction }) {
  const { t, formatNumber, formatToman, formatDateTime } = useBillingFormat();
  const gatewayName = (code: string) =>
    code in GATEWAY_LABEL_KEYS ? t(GATEWAY_LABEL_KEYS[code as TPaymentGatewayCode]) : code;
  const codes = useMemo(
    () =>
      Array.from(
        new Set([
          ...collectGatewayCodes(transaction.meta),
          ...collectGatewayCodes(transaction.verify_payload),
          ...collectGatewayCodes(transaction.callback_payload),
        ])
      ),
    [transaction.callback_payload, transaction.meta, transaction.verify_payload]
  );

  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-2 gap-2 text-12 text-secondary md:grid-cols-3">
        <span>{t("transactions.detail.gateway", { value: gatewayName(transaction.gateway_code) })}</span>
        <span>{t("transactions.detail.token", { value: transaction.gateway_token || "—" })}</span>
        <span>{t("transactions.detail.ref_id", { value: transaction.gateway_ref_id || "—" })}</span>
        <span>{t("transactions.detail.amount", { value: formatToman(transaction.amount_toman) })}</span>
        <span>{t("transactions.detail.gateway_amount", { value: formatToman(transaction.gateway_amount) })}</span>
        <span>{t("transactions.detail.fee", { value: formatToman(transaction.gateway_fee) })}</span>
        <span>{t("transactions.detail.invoice", { value: transaction.invoice_number || "—" })}</span>
        <span>{t("transactions.detail.payer", { value: transaction.user_detail?.display_name || "—" })}</span>
        <span>{t("transactions.detail.payer_email", { value: transaction.user_detail?.email || "—" })}</span>
        <span>{t("transactions.detail.attempts", { value: formatNumber(transaction.attempts) })}</span>
        <span>{t("transactions.detail.created", { value: formatDateTime(transaction.created_at) })}</span>
        <span>{t("transactions.detail.verified", { value: formatDateTime(transaction.verified_at) })}</span>
        <span>{t("transactions.detail.paid", { value: formatDateTime(transaction.paid_at) })}</span>
      </div>

      {transaction.failure_reason && (
        <p className="text-12 text-danger-primary">
          {t("transactions.detail.failure", { reason: transaction.failure_reason })}
        </p>
      )}

      <div className="flex flex-col gap-1">
        <span className="text-11 text-tertiary">{t("transactions.detail.codes_title")}</span>
        {codes.length ? (
          <div className="flex flex-wrap gap-1">
            {codes.map((code) => (
              <Badge key={code} size="xs" variant="neutral" label={code} />
            ))}
          </div>
        ) : (
          <span className="text-12 text-tertiary">{t("transactions.detail.codes_empty")}</span>
        )}
      </div>

      <JsonBlock label={t("transactions.payload.callback")} payload={transaction.callback_payload} />
      <JsonBlock label={t("transactions.payload.verify")} payload={transaction.verify_payload} />
      <JsonBlock label={t("transactions.payload.meta")} payload={transaction.meta} />
    </div>
  );
}

function InvoiceDetails({ invoiceId }: { invoiceId: string }) {
  const { t, formatNumber, formatToman, formatDateTime } = useBillingFormat();
  const { data, error, isLoading } = useSWR(`billing-invoice-detail-${invoiceId}`, () =>
    BillingService.invoice(invoiceId)
  );
  const gatewayName = (code: string) =>
    code in GATEWAY_LABEL_KEYS ? t(GATEWAY_LABEL_KEYS[code as TPaymentGatewayCode]) : code;

  if (isLoading) return <BillingEmptyState message={t("invoices.detail.loading")} />;
  if (error || !data) return <BillingEmptyState message={getErrorMessage(error, t("invoices.detail.load_failed"))} />;

  const transactions = data.transactions ?? [];
  const cycleName = (cycle: TBillingCycle, months = 1) => {
    if (months > 1) return t("billing.cycle.months", { count: formatNumber(months) });
    return BILLING_CYCLE_LABEL_KEYS[cycle] ? t(BILLING_CYCLE_LABEL_KEYS[cycle]) : cycle;
  };

  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-2 gap-2 text-12 text-secondary md:grid-cols-3">
        <span>{t("invoices.detail.number", { value: data.number })}</span>
        <span>{t("invoices.detail.plan", { value: data.plan_code || data.plan })}</span>
        <span>{t("invoices.detail.cycle", { value: cycleName(data.cycle, data.months) })}</span>
        <span>{t("invoices.detail.seats", { value: formatNumber(data.seats) })}</span>
        <span>{t("invoices.detail.subtotal", { value: formatToman(data.subtotal_toman) })}</span>
        <span>{t("invoices.detail.discount", { value: formatToman(data.discount_toman) })}</span>
        <span>{t("invoices.detail.total", { value: formatToman(data.total_toman) })}</span>
        <span>{t("invoices.detail.issued", { value: formatDateTime(data.issued_at) })}</span>
        <span>{t("invoices.detail.due", { value: formatDateTime(data.due_at) })}</span>
      </div>

      {data.notes && <p className="text-12 text-tertiary">{t("invoices.detail.notes", { value: data.notes })}</p>}

      <div className="flex flex-col gap-2">
        <span className="text-11 text-tertiary">{t("invoices.detail.transactions_title")}</span>
        {transactions.length === 0 ? (
          <span className="text-12 text-tertiary">{t("invoices.detail.transactions_empty")}</span>
        ) : (
          transactions.map((transaction) => (
            <div key={transaction.id} className="rounded-custom flex flex-col gap-2 border border-subtle p-3">
              <div className="flex flex-wrap items-center gap-2">
                <Badge
                  size="xs"
                  variant={TRANSACTION_STATUS_VARIANTS[transaction.status]}
                  label={t(TRANSACTION_STATUS_LABEL_KEYS[transaction.status])}
                />
                <span className="text-12 text-secondary">
                  {gatewayName(transaction.gateway_code)} • {formatToman(transaction.amount_toman)}
                </span>
              </div>
              <TransactionDetails transaction={transaction} />
            </div>
          ))
        )}
      </div>

      <JsonBlock label={t("invoices.payload.meta")} payload={data.metadata} />
    </div>
  );
}

export default function BillingTransactionsPage() {
  const { t, formatNumber, formatToman, formatDateTime, paginationLabels } = useBillingFormat();
  const [activeTab, setActiveTab] = useState<TTab>("transactions");

  const gatewayName = (code: string) =>
    code in GATEWAY_LABEL_KEYS ? t(GATEWAY_LABEL_KEYS[code as TPaymentGatewayCode]) : code;
  const cycleName = (cycle: TBillingCycle, months = 1) => {
    if (months > 1) return t("billing.cycle.months", { count: formatNumber(months) });
    return BILLING_CYCLE_LABEL_KEYS[cycle] ? t(BILLING_CYCLE_LABEL_KEYS[cycle]) : cycle;
  };
  const transactionStatusName = (status: TPaymentTransactionStatus) => t(TRANSACTION_STATUS_LABEL_KEYS[status]);
  const invoiceStatusName = (status: TInvoiceStatus) => t(INVOICE_STATUS_LABEL_KEYS[status]);

  /* transactions */
  const [transactionStatus, setTransactionStatus] = useState<TPaymentTransactionStatus | "all">("all");
  const [transactionGateway, setTransactionGateway] = useState<TPaymentGatewayCode | "all">("all");
  const [transactionSearch, setTransactionSearch] = useState("");
  const [transactionPage, setTransactionPage] = useState(1);
  const [transactionPerPage, setTransactionPerPage] = useState(DEFAULT_BILLING_PER_PAGE);
  const [expandedTransaction, setExpandedTransaction] = useState<string | null>(null);
  const debouncedTransactionSearch = useDebouncedValue(transactionSearch);

  /* invoices */
  const [invoiceStatuses, setInvoiceStatuses] = useState<TInvoiceStatus[]>([]);
  const [invoiceCycle, setInvoiceCycle] = useState<TBillingCycle | "all">("all");
  const [invoiceSearch, setInvoiceSearch] = useState("");
  const [invoicePage, setInvoicePage] = useState(1);
  const [invoicePerPage, setInvoicePerPage] = useState(DEFAULT_BILLING_PER_PAGE);
  const [expandedInvoice, setExpandedInvoice] = useState<string | null>(null);
  const debouncedInvoiceSearch = useDebouncedValue(invoiceSearch);

  const transactionParams = useMemo(
    () => ({
      cursor: pageToCursor(transactionPage, transactionPerPage),
      gateway_code: transactionGateway === "all" ? undefined : transactionGateway,
      per_page: transactionPerPage,
      search: debouncedTransactionSearch.trim() || undefined,
      // The transaction endpoint filters on an exact status match, so a single value is sent.
      status: transactionStatus === "all" ? undefined : transactionStatus,
    }),
    [debouncedTransactionSearch, transactionGateway, transactionPage, transactionPerPage, transactionStatus]
  );

  const invoiceParams = useMemo(
    () => ({
      cursor: pageToCursor(invoicePage, invoicePerPage),
      cycle: invoiceCycle === "all" ? undefined : invoiceCycle,
      per_page: invoicePerPage,
      search: debouncedInvoiceSearch.trim() || undefined,
      // The invoice endpoint splits this value on commas, so several statuses arrive at once.
      status: invoiceStatuses.length ? invoiceStatuses.join(",") : undefined,
    }),
    [debouncedInvoiceSearch, invoiceCycle, invoicePage, invoicePerPage, invoiceStatuses]
  );

  const {
    data: transactionData,
    error: transactionError,
    isLoading: isTransactionLoading,
  } = useSWR(BILLING_TRANSACTIONS(transactionParams), () => BillingService.transactions(transactionParams));

  const {
    data: invoiceData,
    error: invoiceError,
    isLoading: isInvoiceLoading,
  } = useSWR(BILLING_INVOICES(invoiceParams), () => BillingService.invoices(invoiceParams));

  const transactions = useMemo<TPaymentTransaction[]>(() => transactionData?.results ?? [], [transactionData]);
  const invoices = useMemo<TInvoice[]>(() => invoiceData?.results ?? [], [invoiceData]);

  const transactionPageCount = Math.max(1, transactionData?.total_pages ?? 1);
  const invoicePageCount = Math.max(1, invoiceData?.total_pages ?? 1);
  const transactionTotal = transactionData?.total_results ?? 0;
  const invoiceTotal = invoiceData?.total_results ?? 0;
  const transactionRangeStart = (transactionPage - 1) * transactionPerPage + 1;
  const transactionRangeEnd = transactionRangeStart + transactions.length - 1;
  const invoiceRangeStart = (invoicePage - 1) * invoicePerPage + 1;
  const invoiceRangeEnd = invoiceRangeStart + invoices.length - 1;

  const toggleInvoiceStatus = useCallback((status: TInvoiceStatus) => {
    setInvoicePage(1);
    setInvoiceStatuses((previous) =>
      previous.includes(status) ? previous.filter((item) => item !== status) : [...previous, status]
    );
  }, []);

  const toggleExpandedTransaction = useCallback((transactionId: string) => {
    setExpandedTransaction((previous) => (previous === transactionId ? null : transactionId));
  }, []);

  const toggleExpandedInvoice = useCallback((invoiceId: string) => {
    setExpandedInvoice((previous) => (previous === invoiceId ? null : invoiceId));
  }, []);

  const [isExporting, setIsExporting] = useState(false);

  // Built once per export so the success and fallback paths write the same columns.
  const transactionColumns = (): TCsvColumn<TPaymentTransaction>[] => [
    { label: t("transactions.csv.id"), value: (row) => row.id },
    { label: t("transactions.csv.invoice_number"), value: (row) => row.invoice_number ?? "" },
    { label: t("transactions.csv.amount"), value: (row) => row.amount_toman },
    { label: t("transactions.csv.gateway"), value: (row) => gatewayName(row.gateway_code) },
    { label: t("transactions.csv.status"), value: (row) => transactionStatusName(row.status) },
    { label: t("transactions.csv.gateway_ref"), value: (row) => row.gateway_ref_id ?? "" },
    { label: t("transactions.csv.gateway_token"), value: (row) => row.gateway_token ?? "" },
    { label: t("transactions.csv.user_name"), value: (row) => row.user_detail?.display_name ?? "" },
    { label: t("transactions.csv.user_email"), value: (row) => row.user_detail?.email ?? "" },
    { label: t("transactions.csv.attempts"), value: (row) => row.attempts },
    { label: t("transactions.csv.failure"), value: (row) => row.failure_reason ?? "" },
    { label: t("transactions.csv.created"), value: (row) => formatDateTime(row.created_at) },
    { label: t("transactions.csv.paid"), value: (row) => formatDateTime(row.paid_at) },
    { label: t("transactions.csv.verified"), value: (row) => formatDateTime(row.verified_at) },
    { label: t("transactions.csv.iso"), value: (row) => row.created_at },
  ];

  const invoiceColumns = (): TCsvColumn<TInvoice>[] => [
    { label: t("invoices.csv.id"), value: (row) => row.id },
    { label: t("invoices.csv.number"), value: (row) => row.number },
    { label: t("invoices.csv.plan"), value: (row) => row.plan_code || row.plan },
    { label: t("invoices.csv.cycle"), value: (row) => cycleName(row.cycle, row.months) },
    { label: t("invoices.csv.seats"), value: (row) => row.seats },
    { label: t("invoices.csv.subtotal"), value: (row) => row.subtotal_toman },
    { label: t("invoices.csv.discount"), value: (row) => row.discount_toman },
    { label: t("invoices.csv.total"), value: (row) => row.total_toman },
    { label: t("invoices.csv.status"), value: (row) => invoiceStatusName(row.status) },
    { label: t("invoices.csv.user_name"), value: (row) => row.user_detail?.display_name ?? "" },
    { label: t("invoices.csv.user_email"), value: (row) => row.user_detail?.email ?? "" },
    { label: t("invoices.csv.issued"), value: (row) => formatDateTime(row.issued_at || row.created_at) },
    { label: t("invoices.csv.paid"), value: (row) => formatDateTime(row.paid_at) },
    { label: t("invoices.csv.due"), value: (row) => formatDateTime(row.due_at) },
    { label: t("invoices.csv.notes"), value: (row) => row.notes ?? "" },
    { label: t("invoices.csv.iso"), value: (row) => row.created_at },
  ];

  const handleExportCsv = async () => {
    try {
      setIsExporting(true);
      const timestamp = new Date().toISOString().slice(0, 10);

      if (activeTab === "transactions") {
        let exportRows = transactions;
        if (transactionTotal > transactions.length) {
          const fullData = await BillingService.transactions({
            ...transactionParams,
            per_page: Math.min(transactionTotal, 2000),
            cursor: makeBillingCursor(Math.min(transactionTotal, 2000), 0),
          });
          if (fullData?.results) {
            exportRows = fullData.results;
          }
        }

        downloadCsv(`billing-transactions-${timestamp}`, transactionColumns(), exportRows);
      } else {
        let exportRows = invoices;
        if (invoiceTotal > invoices.length) {
          const fullData = await BillingService.invoices({
            ...invoiceParams,
            per_page: Math.min(invoiceTotal, 2000),
            cursor: makeBillingCursor(Math.min(invoiceTotal, 2000), 0),
          });
          if (fullData?.results) {
            exportRows = fullData.results;
          }
        }

        downloadCsv(`billing-invoices-${timestamp}`, invoiceColumns(), exportRows);
      }
    } catch {
      const timestamp = new Date().toISOString().slice(0, 10);
      if (activeTab === "transactions") {
        downloadCsv(`billing-transactions-${timestamp}`, transactionColumns(), transactions);
      } else {
        downloadCsv(`billing-invoices-${timestamp}`, invoiceColumns(), invoices);
      }
    } finally {
      setIsExporting(false);
    }
  };

  const hasItemsToExport = activeTab === "transactions" ? transactions.length > 0 : invoices.length > 0;

  const exportAction = (
    <Button
      variant="secondary"
      size="sm"
      stretch="auto"
      label={activeTab === "transactions" ? t("transactions.export") : t("invoices.export")}
      icon={<Download className="h-3.5 w-3.5" />}
      disabled={!hasItemsToExport || isExporting}
      loading={isExporting}
      onClick={handleExportCsv}
    />
  );

  return (
    <BillingRTLFrame title={t("transactions.title")} description={t("transactions.description")} actions={exportAction}>
      <div className="flex items-center gap-1">
        <Button
          variant={activeTab === "transactions" ? "primary" : "secondary"}
          size="sm"
          stretch="auto"
          label={t("transactions.tab")}
          aria-pressed={activeTab === "transactions"}
          onClick={() => setActiveTab("transactions")}
        />
        <Button
          variant={activeTab === "invoices" ? "primary" : "secondary"}
          size="sm"
          stretch="auto"
          label={t("invoices.tab")}
          aria-pressed={activeTab === "invoices"}
          onClick={() => setActiveTab("invoices")}
        />
      </div>

      {activeTab === "transactions" ? (
        <>
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex min-w-56 flex-col gap-1">
              <label className="text-13 text-tertiary" htmlFor="transaction-search">
                {t("transactions.search")}
              </label>
              <Input
                id="transaction-search"
                size="lg"
                placeholder={t("transactions.search_placeholder")}
                value={transactionSearch}
                onChange={(event) => {
                  setTransactionSearch(event.target.value);
                  setTransactionPage(1);
                }}
              />
            </div>

            <div className="flex min-w-48 flex-col gap-1">
              <span className="text-13 text-tertiary">{t("transactions.status")}</span>
              <Select
                value={transactionStatus}
                onValueChange={(value) => {
                  if (!value) return;
                  setTransactionStatus(value as TPaymentTransactionStatus | "all");
                  setTransactionPage(1);
                }}
              >
                <SelectTrigger size="lg" placeholder={t("transactions.all_statuses")} />
                <SelectContent>
                  <SelectList>
                    <SelectItem size="lg" value="all" label={t("transactions.all_statuses")} />
                    <SelectItem size="lg" value="paid" label={transactionStatusName("paid")} />
                    <SelectItem size="lg" value="pending" label={transactionStatusName("pending")} />
                    <SelectItem size="lg" value="redirected" label={transactionStatusName("redirected")} />
                    <SelectItem size="lg" value="processing" label={transactionStatusName("processing")} />
                    <SelectItem size="lg" value="failed" label={transactionStatusName("failed")} />
                    <SelectItem size="lg" value="unavailable" label={transactionStatusName("unavailable")} />
                    <SelectItem size="lg" value="reversed" label={transactionStatusName("reversed")} />
                  </SelectList>
                </SelectContent>
              </Select>
            </div>

            <div className="flex min-w-48 flex-col gap-1">
              <span className="text-13 text-tertiary">{t("transactions.gateway")}</span>
              <Select
                value={transactionGateway}
                onValueChange={(value) => {
                  if (!value) return;
                  setTransactionGateway(value as TPaymentGatewayCode | "all");
                  setTransactionPage(1);
                }}
              >
                <SelectTrigger size="lg" placeholder={t("transactions.all_gateways")} />
                <SelectContent>
                  <SelectList>
                    <SelectItem size="lg" value="all" label={t("transactions.all_gateways")} />
                    {SUPPORTED_GATEWAY_CODES.map((code) => (
                      <SelectItem key={code} size="lg" value={code} label={gatewayName(code)} />
                    ))}
                  </SelectList>
                </SelectContent>
              </Select>
            </div>
          </div>

          {isTransactionLoading && <BillingEmptyState message={t("transactions.loading")} />}
          {!isTransactionLoading && transactionError && (
            <BillingEmptyState message={getErrorMessage(transactionError, t("transactions.load_failed"))} />
          )}
          {!isTransactionLoading && !transactionError && transactions.length === 0 && (
            <BillingEmptyState message={t("transactions.empty")} />
          )}

          <ul className="flex flex-col gap-2">
            {transactions.map((transaction) => {
              const isExpanded = expandedTransaction === transaction.id;
              return (
                <li key={transaction.id} className="rounded-custom flex flex-col gap-2 border border-subtle p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge
                      size="xs"
                      variant={TRANSACTION_STATUS_VARIANTS[transaction.status]}
                      label={transactionStatusName(transaction.status)}
                    />
                    <span className="text-13 text-primary">{gatewayName(transaction.gateway_code)}</span>
                    <span className="text-12 text-secondary">{formatToman(transaction.amount_toman)}</span>
                    {transaction.user_detail?.email && (
                      <span className="text-11 text-tertiary">
                        {t("transactions.row.payer", { email: transaction.user_detail.email })}
                      </span>
                    )}
                    {transaction.invoice_number && (
                      <span className="text-11 text-tertiary">
                        {t("transactions.row.invoice", { number: transaction.invoice_number })}
                      </span>
                    )}
                    <span className="text-11 text-tertiary">{formatDateTime(transaction.created_at)}</span>
                    <Button
                      variant="secondary"
                      size="sm"
                      stretch="auto"
                      label={isExpanded ? t("transactions.close_details") : t("transactions.open_details")}
                      aria-expanded={isExpanded}
                      onClick={() => toggleExpandedTransaction(transaction.id)}
                    />
                  </div>
                  {isExpanded && <TransactionDetails transaction={transaction} />}
                </li>
              );
            })}
          </ul>

          {transactionTotal > 0 && (
            <div className="flex flex-col gap-2">
              <p className="text-body-sm-regular text-secondary">
                {t("transactions.range", {
                  start: formatNumber(transactionRangeStart),
                  end: formatNumber(transactionRangeEnd),
                  total: formatNumber(transactionTotal),
                })}
              </p>
              <Pagination
                page={transactionPage}
                pageCount={transactionPageCount}
                onPageChange={setTransactionPage}
                labels={paginationLabels}
                pageSize={{
                  value: transactionPerPage,
                  options: BILLING_PAGE_SIZE_OPTIONS,
                  onValueChange: (pageSize: number) => {
                    setTransactionPerPage(pageSize);
                    setTransactionPage(1);
                  },
                }}
              />
            </div>
          )}
        </>
      ) : (
        <>
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex min-w-56 flex-col gap-1">
              <label className="text-13 text-tertiary" htmlFor="invoice-search">
                {t("transactions.search")}
              </label>
              <Input
                id="invoice-search"
                size="lg"
                placeholder={t("invoices.search_placeholder")}
                value={invoiceSearch}
                onChange={(event) => {
                  setInvoiceSearch(event.target.value);
                  setInvoicePage(1);
                }}
              />
            </div>

            <div className="flex min-w-48 flex-col gap-1">
              <span className="text-13 text-tertiary">{t("invoices.cycle")}</span>
              <Select
                value={invoiceCycle}
                onValueChange={(value) => {
                  if (!value) return;
                  setInvoiceCycle(value as TBillingCycle | "all");
                  setInvoicePage(1);
                }}
              >
                <SelectTrigger size="lg" placeholder={t("invoices.all_cycles")} />
                <SelectContent>
                  <SelectList>
                    <SelectItem size="lg" value="all" label={t("invoices.all_cycles")} />
                    <SelectItem size="lg" value="monthly" label={cycleName("monthly")} />
                    <SelectItem size="lg" value="yearly" label={cycleName("yearly")} />
                  </SelectList>
                </SelectContent>
              </Select>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1">
            <span className="text-13 text-tertiary">{t("invoices.status_label")}</span>
            {(Object.keys(INVOICE_STATUS_LABEL_KEYS) as TInvoiceStatus[]).map((status) => (
              <Button
                key={status}
                variant={invoiceStatuses.includes(status) ? "primary" : "secondary"}
                size="xs"
                stretch="auto"
                label={invoiceStatusName(status)}
                aria-pressed={invoiceStatuses.includes(status)}
                onClick={() => toggleInvoiceStatus(status)}
              />
            ))}
          </div>

          {isInvoiceLoading && <BillingEmptyState message={t("invoices.loading")} />}
          {!isInvoiceLoading && invoiceError && (
            <BillingEmptyState message={getErrorMessage(invoiceError, t("invoices.load_failed"))} />
          )}
          {!isInvoiceLoading && !invoiceError && invoices.length === 0 && (
            <BillingEmptyState message={t("invoices.empty")} />
          )}

          <ul className="flex flex-col gap-2">
            {invoices.map((invoice) => {
              const isExpanded = expandedInvoice === invoice.id;
              return (
                <li key={invoice.id} className="rounded-custom flex flex-col gap-2 border border-subtle p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge
                      size="xs"
                      variant={INVOICE_STATUS_VARIANTS[invoice.status]}
                      label={invoiceStatusName(invoice.status)}
                    />
                    <span className="text-13 text-primary">{invoice.number}</span>
                    <span className="text-12 text-secondary">{formatToman(invoice.total_toman)}</span>
                    <span className="text-11 text-tertiary">
                      {t("invoices.row.summary", {
                        plan: invoice.plan_code || invoice.plan,
                        cycle: cycleName(invoice.cycle, invoice.months),
                        seats: formatNumber(invoice.seats),
                      })}
                    </span>
                    <span className="text-11 text-tertiary">{invoice.user_detail?.email}</span>
                    <span className="text-11 text-tertiary">{formatDateTime(invoice.created_at)}</span>
                    <Button
                      variant="secondary"
                      size="sm"
                      stretch="auto"
                      label={isExpanded ? t("transactions.close_details") : t("transactions.open_details")}
                      aria-expanded={isExpanded}
                      onClick={() => toggleExpandedInvoice(invoice.id)}
                    />
                  </div>
                  {isExpanded && <InvoiceDetails invoiceId={invoice.id} />}
                </li>
              );
            })}
          </ul>

          {invoiceTotal > 0 && (
            <div className="flex flex-col gap-2">
              <p className="text-body-sm-regular text-secondary">
                {t("invoices.range", {
                  start: formatNumber(invoiceRangeStart),
                  end: formatNumber(invoiceRangeEnd),
                  total: formatNumber(invoiceTotal),
                })}
              </p>
              <Pagination
                page={invoicePage}
                pageCount={invoicePageCount}
                onPageChange={setInvoicePage}
                labels={paginationLabels}
                pageSize={{
                  value: invoicePerPage,
                  options: BILLING_PAGE_SIZE_OPTIONS,
                  onValueChange: (pageSize: number) => {
                    setInvoicePerPage(pageSize);
                    setInvoicePage(1);
                  },
                }}
              />
            </div>
          )}
        </>
      )}
    </BillingRTLFrame>
  );
}
