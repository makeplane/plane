/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
import type { TAIAction } from "@plane/types";

type TProps = {
  action: TAIAction;
  /** false while the turn is still going or a decision is on its way */
  canDecide: boolean;
  onDecide: (decision: "approve" | "reject") => void;
};

/** A change waiting for the user's yes. Everything shown comes from the server's own data. */
export function ActionCard({ action, canDecide, onDecide }: TProps) {
  const { t, currentLocale } = useTranslation();

  /** The server sends stored values; priorities and dates are shown as the rest of the app shows them. */
  const shown = (field: string, value: string | null | undefined) => {
    if (!value) return t("assistant.card.empty");
    if (field === "priority") return t(`assistant.priority.${value}`);
    if (field === "start" || field === "due")
      return new Intl.DateTimeFormat(currentLocale, { dateStyle: "medium", timeZone: "UTC" }).format(new Date(value));
    return value;
  };

  return (
    <div className="flex flex-col gap-2 rounded-lg border border-strong bg-surface-2 p-3">
      <span className="text-body-sm-semibold text-primary">{t(`assistant.tools.${action.tool}`)}</span>
      <span dir="auto" className="text-body-xs-medium break-words text-secondary">
        {action.preview.target}
      </span>
      {action.preview.changes.map((change) => (
        <div key={change.field} className="flex flex-col text-body-xs-regular">
          <span className="text-tertiary">{t(`assistant.fields.${change.field}`)}</span>
          <span className="flex flex-wrap items-baseline gap-1 break-words text-primary">
            {change.from !== undefined && (
              <>
                <bdi className="text-tertiary line-through">{shown(change.field, change.from)}</bdi>
                {/* the arrow follows the direction of the page, not of the values */}
                <span aria-hidden className="rtl:hidden">
                  →
                </span>
                <span aria-hidden className="hidden rtl:inline">
                  ←
                </span>
              </>
            )}
            <bdi className="min-w-0 whitespace-pre-wrap">{shown(change.field, change.to)}</bdi>
          </span>
        </div>
      ))}
      {action.state === "pending" ? (
        <div className="flex gap-2 pt-1">
          <Button
            variant="primary"
            stretch="auto"
            size="sm"
            label={t("assistant.card.approve")}
            disabled={!canDecide}
            onClick={() => onDecide("approve")}
          />
          <Button
            variant="secondary"
            stretch="auto"
            size="sm"
            label={t("assistant.card.reject")}
            disabled={!canDecide}
            onClick={() => onDecide("reject")}
          />
        </div>
      ) : (
        <span className="text-body-xs-medium text-secondary">
          {t(`assistant.card.state_${action.state}`)}
          {action.state === "failed" && action.result?.error ? ` — ${action.result.error}` : ""}
        </span>
      )}
    </div>
  );
}
