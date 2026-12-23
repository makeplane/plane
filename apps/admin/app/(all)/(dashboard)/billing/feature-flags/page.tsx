/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useMemo, useState } from "react";
import useSWR from "swr";
import { BillingService, BILLING_FEATURE_FLAGS } from "@plane/services";
import type { TFeatureFlag, TBillingLimitType } from "@plane/types";
import { Badge } from "@makeplane/propel/components/badge";
import { Switch } from "@makeplane/propel/components/switch";
import type { TAdminMessageKey } from "@/i18n/admin-messages";

import { BillingEmptyState, BillingNav, BillingRTLFrame, BillingSection } from "../components/billing-layout";
import { useBillingFormat } from "../use-billing-format";
import { getErrorMessage } from "../utils";

const LIMIT_TYPE_LABEL_KEYS: Record<TBillingLimitType, TAdminMessageKey> = {
  boolean: "featureflags.limit.boolean",
  number: "featureflags.limit.number",
  unlimited: "featureflags.limit.unlimited",
};

export default function BillingFeatureFlagsPage() {
  const { t } = useBillingFormat();
  const { data, error, isLoading, mutate } = useSWR(BILLING_FEATURE_FLAGS({}), () => BillingService.featureFlags({}));
  const [updatingId, setUpdatingId] = useState<string | null>(null);

  const flags = useMemo<TFeatureFlag[]>(() => data?.results ?? [], [data]);

  const handleToggleActive = useCallback(
    async (flag: TFeatureFlag) => {
      setUpdatingId(flag.id);
      try {
        await BillingService.updateFeatureFlag(flag.id, { is_active: !flag.is_active });
        await mutate();
      } catch (err) {
        console.error("Failed to toggle feature flag", err);
      } finally {
        setUpdatingId(null);
      }
    },
    [mutate]
  );

  // Group by category preserving backend order (category, code)
  const categories = useMemo(() => {
    const map = new Map<string, TFeatureFlag[]>();
    for (const flag of flags) {
      if (!map.has(flag.category)) {
        map.set(flag.category, []);
      }
      map.get(flag.category)!.push(flag);
    }
    return map;
  }, [flags]);

  const pageTitle = t("featureflags.title");
  const pageDescription = t("featureflags.description");

  if (isLoading) {
    return (
      <BillingRTLFrame title={pageTitle} description={pageDescription}>
        <BillingNav />
        <BillingEmptyState message={t("featureflags.loading")} />
      </BillingRTLFrame>
    );
  }

  if (error) {
    return (
      <BillingRTLFrame title={pageTitle} description={pageDescription}>
        <BillingNav />
        <BillingEmptyState message={getErrorMessage(error, t("featureflags.load_failed"))} />
      </BillingRTLFrame>
    );
  }

  if (flags.length === 0) {
    return (
      <BillingRTLFrame title={pageTitle} description={pageDescription}>
        <BillingNav />
        <BillingEmptyState message={t("featureflags.empty")} />
      </BillingRTLFrame>
    );
  }

  return (
    <BillingRTLFrame title={pageTitle} description={pageDescription}>
      <BillingNav />

      {Array.from(categories.entries()).map(([category, categoryFlags]) => (
        <BillingSection key={category} title={category}>
          <ul className="flex flex-col gap-2" role="list">
            {categoryFlags.map((flag) => (
              <li
                key={flag.id}
                className={
                  "rounded-custom flex flex-col gap-2 border border-subtle p-3 " + (flag.is_active ? "" : "opacity-50")
                }
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                    <span className="truncate text-13 text-primary">{flag.name}</span>
                    <span className="font-mono text-12 text-tertiary">{flag.code}</span>
                    {flag.description && <span className="truncate text-11 text-tertiary">{flag.description}</span>}
                  </div>
                  <div className="flex items-center gap-3">
                    <Badge size="xs" variant="info" label={t(LIMIT_TYPE_LABEL_KEYS[flag.limit_type])} />
                    {flag.limit_type === "number" && flag.unit_label && (
                      <span className="text-12 text-tertiary">
                        {t("featureflags.unit", { value: flag.unit_label })}
                      </span>
                    )}
                    <div className="flex items-center gap-1.5 border-r border-subtle pr-3">
                      <span className="text-12 text-tertiary">
                        {flag.is_active ? t("featureflags.active") : t("featureflags.inactive")}
                      </span>
                      <Switch
                        size="sm"
                        checked={flag.is_active}
                        disabled={updatingId === flag.id}
                        onCheckedChange={() => handleToggleActive(flag)}
                        aria-label={t("featureflags.aria", { name: flag.name })}
                      />
                    </div>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </BillingSection>
      ))}
    </BillingRTLFrame>
  );
}
