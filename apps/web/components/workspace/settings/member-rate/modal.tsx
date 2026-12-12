/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import type { FormEvent } from "react";
import { observer } from "mobx-react";
// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Input, InputGroup } from "@makeplane/propel/components/input";
import { SelectField } from "@makeplane/propel/components/select-field";
import { CalendarOutline, DeleteOutline } from "@makeplane/propel/icons";
import { DateSelect } from "@plane/blocks/property-select";
import { setToast } from "@plane/blocks/toast";
import { ESTIMATE_CURRENCIES } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { TEstimateCurrency } from "@plane/types";
import { renderFormattedDate, renderFormattedPayloadDate } from "@plane/utils";
// hooks
import { useUserProfile } from "@/hooks/store/user";
// services
import memberRateService from "@/services/member-rate.service";
import type { TMemberHourlyRate } from "@/services/member-rate.service";
// local imports
import { currentRates, formatRateAmount, useRateCurrencyLabel } from "./helper";

type Props = {
  workspaceSlug: string;
  memberId: string;
  memberName: string;
  /** The member's rates, newest first. */
  rates: TMemberHourlyRate[];
  canEdit: boolean;
  isMultiCurrency: boolean;
  onClose: () => void;
  onChanged: () => Promise<unknown>;
};

export const MemberRateModal = observer(function MemberRateModal(props: Props) {
  const { workspaceSlug, memberId, memberName, rates, canEdit, isMultiCurrency, onClose, onChanged } = props;
  // hooks
  const { t } = useTranslation();
  const { data: userProfile, calendarSystem } = useUserProfile();
  const currencyLabel = useRateCurrencyLabel();
  // states
  const [amount, setAmount] = useState("");
  const [currency, setCurrency] = useState<TEstimateCurrency>(rates[0]?.currency ?? ESTIMATE_CURRENCIES[0]);
  const [startsOn, setStartsOn] = useState<Date | null>(new Date());
  const [isSaving, setIsSaving] = useState(false);
  const [isConfirmingClear, setIsConfirmingClear] = useState(false);
  // derived values
  const activeIds = new Set(currentRates(rates, isMultiCurrency).map((rate) => rate.id));
  const isValid = amount !== "" && Number(amount) >= 0 && startsOn !== null;
  const key = "workspace_settings.settings.members.hourly_rate";

  const run = async (action: () => Promise<void>) => {
    setIsSaving(true);
    try {
      await action();
    } catch (error: unknown) {
      const message = (error as { response?: { data?: { error?: string } } })?.response?.data?.error;
      setToast({ type: "error", title: t("error"), message: message ?? t(`${key}.error`) });
    } finally {
      await onChanged();
      setIsSaving(false);
    }
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const effectiveFrom = renderFormattedPayloadDate(startsOn);
    if (!isValid || !effectiveFrom) return;
    void run(async () => {
      await memberRateService.setRate(workspaceSlug, memberId, { amount, currency, effective_from: effectiveFrom });
      setAmount("");
    });
  };

  const handleClearAll = () => {
    if (!isConfirmingClear) {
      setIsConfirmingClear(true);
      return;
    }
    void run(async () => {
      await memberRateService.clearRates(workspaceSlug, memberId);
      setIsConfirmingClear(false);
    });
  };

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="md">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>{t(`${key}.modal_title`, { name: memberName })}</DialogTitle>
              <DialogDescription>
                {t(`${key}.${isMultiCurrency ? "modal_description_multi" : "modal_description"}`)}
              </DialogDescription>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            <div className="flex flex-col gap-5">
              {canEdit && (
                <form className="flex flex-col gap-4 border-b border-subtle pb-5" onSubmit={handleSubmit}>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <label className="flex min-w-0 flex-col gap-1.5 text-body-xs-medium text-primary">
                      {t(`${key}.amount`)}
                      <InputGroup size="md">
                        <Input
                          size="md"
                          type="number"
                          min={0}
                          step="0.01"
                          dir="ltr"
                          value={amount}
                          onChange={(event) => setAmount(event.target.value)}
                        />
                      </InputGroup>
                    </label>
                    {/* propel sizes the field to its content, so it is stretched to the column here */}
                    <div className="min-w-0 *:w-full [&_[role=combobox]]:w-full">
                      <SelectField<TEstimateCurrency>
                        width="fit"
                        label={t(`${key}.currency`)}
                        size="md"
                        value={currency}
                        onValueChange={(value) => {
                          if (value) setCurrency(value);
                        }}
                        options={ESTIMATE_CURRENCIES.map((code) => ({ value: code, label: currencyLabel(code) }))}
                        itemToStringLabel={currencyLabel}
                      />
                    </div>
                    <div className="flex min-w-0 flex-col gap-1.5 text-body-xs-medium text-primary">
                      {t(`${key}.effective_from`)}
                      <DateSelect
                        value={startsOn}
                        onChange={setStartsOn}
                        icon={<CalendarOutline />}
                        placeholder={t(`${key}.effective_from`)}
                        weekStartsOn={userProfile?.start_of_the_week}
                        calendarSystem={calendarSystem}
                        variant="select-md"
                        className="w-full min-w-0"
                      />
                    </div>
                  </div>
                  <div className="flex justify-end">
                    <Button
                      type="submit"
                      variant="primary"
                      size="md"
                      stretch="auto"
                      label={t(`${key}.save`)}
                      disabled={!isValid || isSaving}
                    />
                  </div>
                </form>
              )}
              <div className="flex flex-col gap-2">
                <span className="text-body-xs-medium text-secondary">{t(`${key}.history`)}</span>
                {rates.length === 0 && (
                  <span className="text-body-xs-regular text-placeholder">{t(`${key}.empty`)}</span>
                )}
                {rates.map((rate) => (
                  <div key={rate.id} className="flex min-h-8 items-center gap-3 text-body-xs-regular">
                    <span className="min-w-0 flex-1 truncate">
                      {formatRateAmount(rate.amount)} {currencyLabel(rate.currency)}
                    </span>
                    {activeIds.has(rate.id) && <Badge variant="neutral" size="sm" label={t(`${key}.current`)} />}
                    <span className="shrink-0 text-tertiary">
                      {renderFormattedDate(rate.effective_from, undefined, calendarSystem)}
                    </span>
                    {canEdit && (
                      <IconButton
                        variant="ghost"
                        size="sm"
                        aria-label={t(`${key}.remove`)}
                        icon={<Icon icon={DeleteOutline} />}
                        disabled={isSaving}
                        onClick={() => void run(() => memberRateService.removeRate(workspaceSlug, memberId, rate.id))}
                      />
                    )}
                  </div>
                ))}
              </div>
              <div className="flex justify-between gap-2 border-t border-subtle pt-4">
                {canEdit && rates.length > 0 ? (
                  <Button
                    variant="secondary"
                    size="md"
                    stretch="auto"
                    label={t(isConfirmingClear ? `${key}.confirm_clear` : `${key}.clear_all`)}
                    disabled={isSaving}
                    onClick={handleClearAll}
                  />
                ) : (
                  <span />
                )}
                <Button variant="secondary" size="md" stretch="auto" label={t("close")} onClick={onClose} />
              </div>
            </div>
          </DialogBody>
        </DialogMain>
      </DialogContent>
    </Dialog>
  );
});
