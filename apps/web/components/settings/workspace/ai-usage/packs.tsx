/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
import type { TAIPackOffer, TAIWorkspaceUsage } from "@plane/types";
// local imports
import { aiQuotaService } from "./shared";

type TProps = {
  workspaceSlug: string;
  purchases: NonNullable<TAIWorkspaceUsage["packs"]>;
  shop: TAIWorkspaceUsage["shop"];
  onChanged: () => Promise<unknown>;
};

export function AITokenPacks({ workspaceSlug, purchases, shop, onChanged }: TProps) {
  const { t, currentLocale } = useTranslation();
  const number = (value: number) => new Intl.NumberFormat(currentLocale).format(value);
  const day = (value: string) =>
    new Intl.DateTimeFormat(currentLocale, { dateStyle: "medium" }).format(new Date(value));
  // the pack waiting for a second press, and the id that makes its purchase happen once
  const [confirming, setConfirming] = useState<{ id: string; requestId: string } | null>(null);
  const [beforePlan, setBeforePlan] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const run = async (action: () => Promise<unknown>, done?: string) => {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      setConfirming(null);
      setMessage(done ?? null);
      await onChanged();
    } catch (error) {
      const reason = (error as { error?: unknown })?.error;
      setMessage(typeof reason === "string" ? reason : t("workspace_settings.settings.ai_usage.buy_failed"));
    } finally {
      setBusy(false);
    }
  };

  const buy = (pack: TAIPackOffer) => {
    if (confirming?.id !== pack.id) {
      setBeforePlan(false);
      setConfirming({ id: pack.id, requestId: crypto.randomUUID() });
      return;
    }
    void run(
      () => aiQuotaService.buyPack(workspaceSlug, pack.id, confirming.requestId, beforePlan),
      t("workspace_settings.settings.ai_usage.bought")
    );
  };

  const terms = (pack: TAIPackOffer) =>
    [
      pack.valid_days
        ? t(
            pack.starts === "first_use"
              ? "workspace_settings.settings.ai_usage.valid_from_use"
              : "workspace_settings.settings.ai_usage.valid_from_purchase",
            { days: number(pack.valid_days) }
          )
        : t("workspace_settings.settings.ai_usage.never_ends"),
      t(`workspace_settings.settings.ai_usage.consume_${pack.consume}`),
      t(`workspace_settings.settings.ai_usage.windows_${pack.windows}`),
    ].join(" · ");

  return (
    <section className="flex flex-col gap-3">
      <h4 className="text-h6-medium text-primary">{t("workspace_settings.settings.ai_usage.packs")}</h4>

      {purchases.length === 0 ? (
        <p className="text-body-xs-regular text-tertiary">{t("workspace_settings.settings.ai_usage.no_packs")}</p>
      ) : (
        <div className="flex flex-col divide-y divide-subtle">
          {purchases.map((purchase) => (
            <div key={purchase.id} className="flex flex-wrap items-center justify-between gap-3 py-2">
              <div className="flex flex-col">
                <span className="text-body-sm-medium text-primary">{purchase.name}</span>
                <span className="text-body-xs-regular text-tertiary">
                  {t("workspace_settings.settings.ai_usage.pack_left", {
                    remaining: number(purchase.remaining),
                    tokens: number(purchase.tokens),
                  })}
                  {purchase.expires_at &&
                    ` · ${t("workspace_settings.settings.ai_usage.until", { date: day(purchase.expires_at) })}`}
                </span>
              </div>
              {purchase.buyer_chooses && purchase.remaining > 0 && shop && (
                <label className="flex items-center gap-1 text-body-xs-regular text-secondary">
                  <input
                    type="checkbox"
                    checked={purchase.before_plan}
                    disabled={busy}
                    onChange={(event) =>
                      void run(() => aiQuotaService.setPurchaseOrder(workspaceSlug, purchase.id, event.target.checked))
                    }
                  />
                  {t("workspace_settings.settings.ai_usage.spend_first")}
                </label>
              )}
            </div>
          ))}
        </div>
      )}

      {shop && shop.packs.length > 0 && (
        <>
          <p className="text-body-xs-regular text-secondary">
            {t("workspace_settings.settings.ai_usage.balance", { balance: number(shop.balance_toman) })}
          </p>
          <div className="grid gap-3 md:grid-cols-2">
            {shop.packs.map((pack) => (
              <div key={pack.id} className="flex flex-col gap-2 rounded-lg border border-subtle p-3">
                <span className="text-body-sm-semibold text-primary">{pack.name}</span>
                <span className="text-body-xs-medium text-secondary">
                  {t("workspace_settings.settings.ai_usage.offer", {
                    tokens: number(pack.tokens),
                    price: number(pack.price_toman),
                  })}
                </span>
                <span className="text-body-xs-regular text-tertiary">{terms(pack)}</span>
                {confirming?.id === pack.id && pack.consume === "buyer" && (
                  <label className="flex items-center gap-1 text-body-xs-regular text-secondary">
                    <input type="checkbox" checked={beforePlan} onChange={(e) => setBeforePlan(e.target.checked)} />
                    {t("workspace_settings.settings.ai_usage.spend_first")}
                  </label>
                )}
                {confirming?.id === pack.id && (
                  <span className="text-body-xs-regular text-secondary">
                    {t("workspace_settings.settings.ai_usage.no_refund")}
                  </span>
                )}
                <div>
                  <Button
                    variant={confirming?.id === pack.id ? "primary" : "secondary"}
                    size="md"
                    stretch="auto"
                    label={t(
                      confirming?.id === pack.id
                        ? "workspace_settings.settings.ai_usage.confirm_buy"
                        : "workspace_settings.settings.ai_usage.buy"
                    )}
                    disabled={busy}
                    onClick={() => buy(pack)}
                  />
                </div>
              </div>
            ))}
          </div>
        </>
      )}
      {message && <p className="text-body-xs-regular text-secondary">{message}</p>}
    </section>
  );
}
