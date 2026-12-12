/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
// services
import type { TMemberHourlyRates } from "@/services/member-rate.service";
// local imports
import { currentRates, formatRateAmount, useRateCurrencyLabel } from "./helper";

type Props = {
  data: TMemberHourlyRates;
  memberId: string;
  /** Suspended members show no rate. */
  isSuspended: boolean;
  onOpen: () => void;
};

export function MemberRateCell(props: Props) {
  const { data, memberId, isSuspended, onOpen } = props;
  const { t } = useTranslation();
  const currencyLabel = useRateCurrencyLabel();

  if (isSuspended || !data.member_ids.includes(memberId)) return <div className="max-w-36 text-placeholder">—</div>;

  const rates = currentRates(
    data.rates.filter((row) => row.member_id === memberId),
    data.multi_currency
  );
  const emptyText = t(`workspace_settings.settings.members.hourly_rate.${data.can_edit ? "set" : "not_set"}`);

  return (
    <button type="button" className="max-w-36 truncate text-left hover:underline" onClick={onOpen}>
      {rates.length > 0 ? (
        rates.map((rate) => (
          <span key={rate.id} className="block truncate">
            {`${formatRateAmount(rate.amount)} ${currencyLabel(rate.currency)}`}
          </span>
        ))
      ) : (
        <span className="text-placeholder">{emptyText}</span>
      )}
    </button>
  );
}
