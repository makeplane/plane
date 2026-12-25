/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Link } from "react-router";
import useSWR from "swr";

import { BillingEmptyState, BillingRTLFrame, BillingSection } from "../billing/components/billing-layout";
import { useBillingFormat } from "../billing/use-billing-format";
import { getErrorMessage } from "../billing/utils";
import { AddServer } from "./add-server";
import { ServerRow } from "./server-row";
import { AI_WORKERS_KEY, aiWorkerService } from "./shared";

export default function AIWorkersPage() {
  const { t, formatNumber } = useBillingFormat();
  const { data, error, isLoading, mutate } = useSWR(AI_WORKERS_KEY, () => aiWorkerService.list(), {
    refreshInterval: 3000,
  });

  return (
    <BillingRTLFrame title={t("menu.ai_workers")} description={t("menu.ai_workers_hint")}>
      <div>
        <Link to="/help/?topic=ai-workers" className="text-body-xs-medium text-accent-primary">
          {t("ai_workers.guide")}
        </Link>
      </div>

      <BillingSection title={t("ai_workers.add_section")}>
        <AddServer onAdded={() => mutate()} />
      </BillingSection>

      <BillingSection title={t("ai_workers.list_section")}>
        {data && (
          <p className="text-body-xs-regular text-tertiary">
            {t("ai_workers.queue", {
              queued: formatNumber(data.queue.queued),
              running: formatNumber(data.queue.running),
            })}
          </p>
        )}
        {error ? (
          <BillingEmptyState message={getErrorMessage(error, t("ai_workers.load_failed"))} />
        ) : isLoading ? (
          <BillingEmptyState message={t("ai_workers.loading")} />
        ) : !data?.workers.length ? (
          <BillingEmptyState message={t("ai_workers.empty")} />
        ) : (
          <div className="flex flex-col divide-y divide-subtle">
            {data.workers.map((worker) => (
              <ServerRow key={worker.id} worker={worker} onChanged={() => mutate()} />
            ))}
          </div>
        )}
      </BillingSection>
    </BillingRTLFrame>
  );
}
