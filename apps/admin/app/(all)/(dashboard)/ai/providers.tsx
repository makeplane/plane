/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Link } from "react-router";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";

import { useAdminLanguage } from "@/hooks/use-admin-language";
import { BillingEmptyState, BillingSection } from "../billing/components/billing-layout";
import { getErrorMessage } from "../billing/utils";
import { ProviderCard } from "./provider-card";
import { ProviderForm } from "./provider-form";
import { AI_PROVIDERS_KEY, aiProviderService } from "./shared";

export function AIProviders() {
  const { t, dir } = useAdminLanguage();
  const { data, error, isLoading, mutate } = useSWR(AI_PROVIDERS_KEY, () => aiProviderService.list());
  const [adding, setAdding] = useState(false);

  return (
    <div dir={dir} className="mb-6">
      <BillingSection title={t("ai_providers.section")}>
        <div>
          <Link to="/help/?topic=ai-models" className="text-body-xs-medium text-accent-primary">
            {t("ai_workers.guide")}
          </Link>
        </div>
        {error ? (
          <BillingEmptyState message={getErrorMessage(error, t("ai_providers.load_failed"))} />
        ) : isLoading ? (
          <BillingEmptyState message={t("ai_workers.loading")} />
        ) : (
          data?.map((provider) => <ProviderCard key={provider.id} provider={provider} onChanged={() => mutate()} />)
        )}
        {adding ? (
          <ProviderForm
            onCancel={() => setAdding(false)}
            onSave={async (values) => {
              await aiProviderService.create(values);
              await mutate();
              setAdding(false);
            }}
          />
        ) : (
          <div>
            <Button
              variant="primary"
              stretch="auto"
              size="lg"
              label={t("ai_providers.add")}
              onClick={() => setAdding(true)}
            />
          </div>
        )}
      </BillingSection>
    </div>
  );
}
