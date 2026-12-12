/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
// local imports
import type { TRateAnswers, TRateRefusal } from "./helper";

type Props = {
  refusal: TRateRefusal;
  /** the refused members who are still picked */
  memberIds: string[];
  answers: TRateAnswers;
  onChange: (answers: TRateAnswers) => void;
  nameOf: (memberId: string) => string;
};

/** Each member without a rate gets an amount, where the user may set pay, or a "none needed" tick. */
export function RateRequiredList(props: Props) {
  const { refusal, memberIds, answers, onChange, nameOf } = props;
  const { t } = useTranslation();
  const currency = t(`project_settings.estimates.currencies.${refusal.currency}`);

  if (memberIds.length === 0) return null;

  const answer = (memberId: string, value: { amount?: string; exempt?: boolean }) =>
    onChange({ ...answers, [memberId]: { ...answers[memberId], ...value } });

  return (
    <div role="alert" className="flex flex-col gap-2 rounded-md border border-danger-strong p-3">
      <p className="text-body-xs-regular text-danger-primary">
        {t("project_settings.members.rate_required.message", { currency })}
      </p>
      {!refusal.can_set_rate && (
        <p className="text-body-xs-regular text-tertiary">{t("project_settings.members.rate_required.admin_only")}</p>
      )}
      <ul className="flex flex-col gap-2">
        {memberIds.map((memberId) => (
          <li key={memberId} className="flex flex-wrap items-center gap-2 text-body-xs-regular text-primary">
            <span className="min-w-0 flex-1 basis-32 truncate">{nameOf(memberId)}</span>
            {refusal.can_set_rate && (
              <input
                type="number"
                min="0"
                step="any"
                aria-label={`${nameOf(memberId)}: ${t("project_settings.members.rate_required.amount", { currency })}`}
                placeholder={t("project_settings.members.rate_required.amount", { currency })}
                value={answers[memberId]?.amount ?? ""}
                disabled={answers[memberId]?.exempt}
                onChange={(event) => answer(memberId, { amount: event.target.value })}
                className="w-56 rounded-md border border-subtle bg-layer-1 px-2 py-1 disabled:opacity-50"
              />
            )}
            <label className="flex items-center gap-1">
              <input
                type="checkbox"
                aria-label={`${nameOf(memberId)}: ${t("project_settings.members.rate_required.exempt")}`}
                checked={answers[memberId]?.exempt ?? false}
                onChange={(event) => answer(memberId, { exempt: event.target.checked })}
              />
              {t("project_settings.members.rate_required.exempt")}
            </label>
          </li>
        ))}
      </ul>
    </div>
  );
}
