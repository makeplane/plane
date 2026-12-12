/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { InfoOutline } from "@makeplane/propel/icons";
// plane imports
import { EEstimateSystem, ESTIMATE_CURRENCIES, ESTIMATE_SYSTEMS, ESTIMATE_TIME_UNITS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { SelectField } from "@makeplane/propel/components/select-field";
import type { TEstimateCurrency, TEstimateSystemKeys, TEstimateTimeUnit } from "@plane/types";
// helpers
import { formatEstimateValue } from "@plane/utils";
import { useParams } from "next/navigation";
import { useEnabledEstimateSystems } from "./helper";
// components
import { UpgradeBadge } from "@/components/workspace/upgrade-badge";
import { RadioInput } from "../radio-select";

type TEstimateCreateStageOne = {
  estimateSystem: TEstimateSystemKeys;
  /** Systems the project can still add, one estimate per type. */
  availableSystems: TEstimateSystemKeys[];
  handleEstimateSystem: (value: TEstimateSystemKeys) => void;
  handleEstimatePoints: (value: string) => void;
  currency: TEstimateCurrency;
  handleCurrency: (value: TEstimateCurrency) => void;
  /** The currency is the project's, so it is stated rather than asked for. */
  isCurrencyFixed: boolean;
  timeUnit: TEstimateTimeUnit;
  handleTimeUnit: (value: TEstimateTimeUnit) => void;
};

export function EstimateCreateStageOne(props: TEstimateCreateStageOne) {
  const { estimateSystem, handleEstimateSystem, handleEstimatePoints, currency, handleCurrency } = props;
  const { timeUnit, handleTimeUnit, availableSystems, isCurrencyFixed } = props;
  const { workspaceSlug } = useParams();
  const isEstimateSystemEnabled = useEnabledEstimateSystems(workspaceSlug?.toString());

  // i18n
  const { t } = useTranslation();

  const currentEstimateSystem = ESTIMATE_SYSTEMS[estimateSystem] || undefined;

  if (!currentEstimateSystem) return <></>;
  return (
    <div className="space-y-6">
      <div className="mb-2 gap-2 sm:flex sm:items-center sm:space-y-0 sm:space-x-10">
        <RadioInput
          options={Object.keys(ESTIMATE_SYSTEMS)
            .map((system) => {
              const currentSystem = system as TEstimateSystemKeys;
              const isEnabled = isEstimateSystemEnabled(currentSystem) && availableSystems.includes(currentSystem);
              if (!isEnabled) return null;
              return {
                label: !ESTIMATE_SYSTEMS[currentSystem]?.is_available ? (
                  <div className="relative flex cursor-no-drop items-center gap-2 text-tertiary">
                    {t(ESTIMATE_SYSTEMS[currentSystem]?.i18n_name)}
                    <Tooltip label={t("common.coming_soon")}>
                      <InfoOutline width={12} height={12} />
                    </Tooltip>
                  </div>
                ) : !isEnabled ? (
                  <div className="relative flex cursor-no-drop items-center gap-2 text-tertiary">
                    {t(ESTIMATE_SYSTEMS[currentSystem]?.i18n_name)}
                    <UpgradeBadge />
                  </div>
                ) : (
                  <div>{t(ESTIMATE_SYSTEMS[currentSystem]?.i18n_name)}</div>
                ),
                value: system,
                disabled: !isEnabled,
              };
            })
            .filter((option) => option !== null)}
          name="estimate-radio-input"
          label={t("project_settings.estimates.create.choose_estimate_system")}
          labelClassName="text-body-xs-medium text-secondary mb-1.5"
          wrapperClassName="relative flex flex-wrap gap-8"
          fieldClassName="relative flex items-center gap-1.5"
          buttonClassName="size-4"
          selected={estimateSystem}
          onChange={(value) => handleEstimateSystem(value as TEstimateSystemKeys)}
        />
      </div>
      {estimateSystem === EEstimateSystem.TIME && (
        <div className="w-60">
          <SelectField<TEstimateTimeUnit>
            label={t("project_settings.estimates.create.time_unit")}
            size="lg"
            value={timeUnit}
            onValueChange={(value) => {
              if (value) handleTimeUnit(value);
            }}
            options={ESTIMATE_TIME_UNITS.map((unit) => ({
              value: unit,
              label: t(`project_settings.estimates.time_units.${unit}`),
            }))}
            itemToStringLabel={(unit) => t(`project_settings.estimates.time_units.${unit}`)}
          />
        </div>
      )}
      {estimateSystem === EEstimateSystem.COST && isCurrencyFixed && (
        <p className="text-body-xs-regular text-secondary">
          {t("project_settings.currency.fixed_for_attribute", {
            currency: t(`project_settings.estimates.currencies.${currency}`),
          })}
        </p>
      )}
      {estimateSystem === EEstimateSystem.COST && !isCurrencyFixed && (
        <div className="w-60">
          <SelectField<TEstimateCurrency>
            label={t("project_settings.estimates.create.currency")}
            size="lg"
            value={currency}
            onValueChange={(value) => {
              if (value) handleCurrency(value);
            }}
            options={ESTIMATE_CURRENCIES.map((code) => ({
              value: code,
              label: t(`project_settings.estimates.currencies.${code}`),
            }))}
            itemToStringLabel={(code) => t(`project_settings.estimates.currencies.${code}`)}
          />
        </div>
      )}
      {ESTIMATE_SYSTEMS[estimateSystem]?.is_available && !ESTIMATE_SYSTEMS[estimateSystem]?.is_ee && (
        <>
          <div className="space-y-1.5">
            <div className="text-body-xs-medium text-secondary">
              {t("project_settings.estimates.create.start_from_scratch")}
            </div>
            <button
              className="block w-full space-y-1 rounded-md border border-subtle bg-layer-2 p-3 py-2.5 text-left hover:bg-layer-2-hover"
              onClick={() => handleEstimatePoints("custom")}
            >
              <p className="text-body-sm-medium">{t("project_settings.estimates.create.custom")}</p>
              <p className="text-caption-sm-regular text-tertiary">
                {/* TODO: Translate here */}
                Add your own <span className="lowercase">{currentEstimateSystem.name}</span> from scratch.
              </p>
            </button>
          </div>

          <div className="space-y-1.5">
            <div className="text-body-xs-medium text-secondary">
              {t("project_settings.estimates.create.choose_template")}
            </div>
            <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              {Object.keys(currentEstimateSystem.templates).map((name) =>
                currentEstimateSystem.templates[name]?.hide ? null : (
                  <button
                    key={name}
                    className="space-y-1 rounded-md border border-subtle bg-layer-2 p-3 py-2.5 text-left hover:bg-layer-2-hover"
                    onClick={() => handleEstimatePoints(name)}
                  >
                    <p className="text-body-sm-medium">{currentEstimateSystem.templates[name]?.title}</p>
                    <p className="text-caption-sm-regular text-tertiary">
                      {currentEstimateSystem.templates[name]?.values
                        ?.map((template) =>
                          formatEstimateValue(template.value, { type: estimateSystem, currency, time_unit: timeUnit })
                        )
                        ?.join(", ")}
                    </p>
                  </button>
                )
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

//
