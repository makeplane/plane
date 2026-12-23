/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export const DEFAULT_BILLING_PER_PAGE = 50;

/**
 * The billing API paginates with a `per_page:offset:is_prev` cursor. Propel Pagination is
 * 1 based, so the offset is always derived from the visible page number.
 */
export const makeBillingCursor = (perPage: number, offset: number) => `${perPage}:${offset}:0`;

export const parseBillingCursor = (
  cursor: string | undefined,
  fallbackPerPage: number = DEFAULT_BILLING_PER_PAGE
): { offset: number; perPage: number } => {
  if (!cursor) return { offset: 0, perPage: fallbackPerPage };

  const [limitPart, offsetPart] = cursor.split(":");
  const parsedLimit = Number.parseInt(limitPart, 10);
  const parsedOffset = Number.parseInt(offsetPart, 10);

  return {
    offset: Number.isFinite(parsedOffset) && parsedOffset > 0 ? parsedOffset : 0,
    perPage: Number.isFinite(parsedLimit) && parsedLimit > 0 ? parsedLimit : fallbackPerPage,
  };
};

export const pageToCursor = (page: number, perPage: number) => makeBillingCursor(perPage, (page - 1) * perPage);

/** Persian is the default; the billing screens pass the admin language's locale when it differs. */
export const BILLING_DEFAULT_LOCALE = "fa-IR";

export const formatNumber = (value: number | null | undefined, locale: string = BILLING_DEFAULT_LOCALE): string =>
  value === null || value === undefined || Number.isNaN(Number(value))
    ? "—"
    : new Intl.NumberFormat(locale).format(Number(value));

export const formatToman = (value: number | null | undefined, locale: string = BILLING_DEFAULT_LOCALE): string => {
  if (value === null || value === undefined) return "—";
  const unit = locale.startsWith("fa") ? "تومان" : "Toman";
  return `${formatNumber(value, locale)} ${unit}`;
};

export const formatDateTime = (value: string | null | undefined, locale: string = BILLING_DEFAULT_LOCALE): string => {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(locale, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
};

export const toSafeNumber = (value: string | number | undefined | null, fallback = 0): number => {
  if (value === undefined || value === null || value === "") return fallback;
  const parsed = typeof value === "number" ? value : Number.parseInt(value, 10);
  return Number.isFinite(parsed) ? parsed : fallback;
};

export const getErrorMessage = (error: unknown, fallback: string): string => {
  if (typeof error === "string" && error.trim()) return error;
  if (error && typeof error === "object") {
    const candidate = error as { detail?: unknown; error?: unknown; message?: unknown };
    for (const value of [candidate.detail, candidate.error, candidate.message]) {
      if (typeof value === "string" && value.trim()) return value;
    }
    if (Array.isArray(candidate.detail)) {
      const first = candidate.detail.find((item) => typeof item === "string");
      if (typeof first === "string") return first;
    }
  }
  return fallback;
};

/** Formats a schedule entry as a human readable range, marking ranges that wrap past midnight. */
export const formatHourRange = (
  startHour: number,
  endHour: number,
  copy: { to: string; overnight: string } = { to: "تا", overnight: " (فراتر از نیمه‌شب)" }
): string => {
  const start = `${String(startHour).padStart(2, "0")}:00`;
  const end = `${String(endHour).padStart(2, "0")}:00`;
  const wraps = endHour <= startHour;
  return `${start} ${copy.to} ${end}${wraps ? copy.overnight : ""}`;
};

export const formatJsonValue = (value: unknown): string => {
  if (value === null || value === undefined) return "—";
  if (typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>);
    if (!entries.length) return "—";
    return entries.map(([key, item]) => `${key}: ${String(item)}`).join(" • ");
  }
  return String(value);
};

/**
 * Escapes a cell value for CSV (RFC 4180):
 * - If it contains commas, double quotes, or newlines, enclose in double quotes.
 * - Any double quotes inside are doubled ("").
 */
export const escapeCsvCell = (value: unknown): string => {
  if (value === null || value === undefined) return "";
  const str = String(value);
  if (/[",\n\r]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
};

export type TCsvColumn<T = Record<string, unknown>> = {
  label: string;
  value: (row: T) => unknown;
};

/**
 * Generates and triggers the download of a CSV file in the browser.
 * Uses UTF-8 BOM (\uFEFF) so Excel on Windows and Mac properly detects UTF-8 Persian text.
 */
export const downloadCsv = <T>(filename: string, columns: TCsvColumn<T>[], rows: T[]) => {
  const headerLine = columns.map((col) => escapeCsvCell(col.label)).join(",");
  const dataLines = rows.map((row) => columns.map((col) => escapeCsvCell(col.value(row))).join(","));

  const csvContent = "\uFEFF" + [headerLine, ...dataLines].join("\r\n");
  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.setAttribute("href", url);
  link.setAttribute("download", filename.endsWith(".csv") ? filename : `${filename}.csv`);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
};
