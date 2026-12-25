/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { Switch } from "@makeplane/propel/components/switch";
import type { TAIPack } from "@plane/types";

import { BillingEmptyState, BillingSection } from "../billing/components/billing-layout";
import { useBillingFormat } from "../billing/use-billing-format";
import { PackForm } from "./pack-form";
import { aiQuotaService } from "./shared";

export function Packs() {
  const { t, formatNumber } = useBillingFormat();
  const { data, mutate } = useSWR("INSTANCE_AI_PACKS", () => aiQuotaService.packs());
  // the id of the pack being edited, "new", or nothing
  const [editing, setEditing] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);

  const done = async () => {
    await mutate();
    setEditing(null);
    setDeleting(null);
  };
  const form = (pack?: TAIPack) => (
    <PackForm
      pack={pack}
      plans={data?.plans ?? []}
      onCancel={() => setEditing(null)}
      onSave={async (values) => {
        await (pack ? aiQuotaService.updatePack(pack.id, values) : aiQuotaService.createPack(values));
        await done();
      }}
    />
  );

  return (
    <BillingSection title={t("ai_quota.packs")}>
      {data?.packs.length === 0 && editing !== "new" && <BillingEmptyState message={t("ai_quota.no_packs")} />}
      <div className="flex flex-col divide-y divide-subtle">
        {data?.packs.map((pack) =>
          editing === pack.id ? (
            <div key={pack.id} className="py-2">
              {form(pack)}
            </div>
          ) : (
            <div key={pack.id} className="flex flex-wrap items-center justify-between gap-3 py-2">
              <div className="flex flex-col">
                <span className="text-body-sm-medium text-primary">{pack.name}</span>
                <span className="text-body-xs-regular text-tertiary">
                  {t("ai_quota.pack_line", {
                    tokens: formatNumber(pack.tokens),
                    price: formatNumber(pack.price_toman),
                    sold: formatNumber(pack.sold_count),
                  })}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  variant="secondary"
                  stretch="auto"
                  size="sm"
                  label={t("common.edit")}
                  onClick={() => setEditing(pack.id)}
                />
                <Button
                  variant="danger-outline"
                  stretch="auto"
                  size="sm"
                  label={t(deleting === pack.id ? "ai_workers.delete_confirm" : "ai_workers.delete")}
                  onClick={async () => {
                    if (deleting !== pack.id) return setDeleting(pack.id);
                    await aiQuotaService.removePack(pack.id);
                    await done();
                  }}
                />
                <Switch
                  size="sm"
                  checked={pack.is_active}
                  onCheckedChange={async (is_active) => {
                    await aiQuotaService.updatePack(pack.id, { is_active });
                    await mutate();
                  }}
                  aria-label={pack.name}
                />
              </div>
            </div>
          )
        )}
      </div>
      {editing === "new" ? (
        form()
      ) : (
        <div>
          <Button
            variant="primary"
            stretch="auto"
            size="md"
            label={t("ai_quota.add_pack")}
            onClick={() => setEditing("new")}
          />
        </div>
      )}
    </BillingSection>
  );
}
