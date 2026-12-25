/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import { Switch } from "@makeplane/propel/components/switch";
import type { TAIPack, TAIPackCatalog } from "@plane/types";

import { useAdminLanguage } from "@/hooks/use-admin-language";
import { getErrorMessage } from "../billing/utils";
import { LabeledSelect } from "./select";
import { toTokens } from "./shared";

type TProps = {
  pack?: TAIPack;
  plans: TAIPackCatalog["plans"];
  onSave: (data: Partial<TAIPack>) => Promise<unknown>;
  onCancel: () => void;
};

export function PackForm({ pack, plans, onSave, onCancel }: TProps) {
  const { t } = useAdminLanguage();
  const [text, setText] = useState({
    name: pack?.name ?? "",
    tokens: pack?.tokens.toString() ?? "",
    price_toman: pack?.price_toman.toString() ?? "",
    valid_days: pack ? (pack.valid_days?.toString() ?? "") : "30",
    monthly_limit: pack?.monthly_limit?.toString() ?? "",
  });
  const [consume, setConsume] = useState(pack?.consume ?? "after_plan");
  const [starts, setStarts] = useState(pack?.starts ?? "purchase");
  const [windows, setWindows] = useState(pack?.windows ?? "free");
  const [memberCap, setMemberCap] = useState(pack?.member_cap_applies ?? true);
  const [chosen, setChosen] = useState<string[]>(pack?.plans ?? []);
  const [message, setMessage] = useState<string | null>(null);

  const save = async () => {
    setMessage(null);
    try {
      await onSave({
        name: text.name.trim(),
        tokens: toTokens(text.tokens) ?? 0,
        price_toman: toTokens(text.price_toman) ?? 0,
        valid_days: toTokens(text.valid_days),
        monthly_limit: toTokens(text.monthly_limit),
        consume,
        starts,
        windows,
        member_cap_applies: memberCap,
        plans: chosen,
      });
    } catch (error) {
      setMessage(getErrorMessage(error, t("ai_workers.save_failed")));
    }
  };

  const box = (key: keyof typeof text, label: string, type: "text" | "number" = "number") => (
    <label className="flex flex-col gap-1">
      <span className="text-body-xs-regular text-tertiary">{label}</span>
      <Input
        size="md"
        type={type}
        value={text[key]}
        onChange={(event) => setText((current) => ({ ...current, [key]: event.target.value }))}
      />
    </label>
  );

  return (
    <div className="flex flex-col gap-3 rounded-md border border-subtle p-3">
      <div className="grid gap-3 md:grid-cols-2">
        {box("name", t("ai_providers.name"), "text")}
        {box("tokens", t("ai_quota.pack_tokens"))}
        {box("price_toman", t("ai_quota.pack_price"))}
        {box("valid_days", t("ai_quota.pack_days"))}
        {box("monthly_limit", t("ai_quota.pack_limit"))}
        <LabeledSelect
          label={t("ai_quota.pack_consume")}
          value={consume}
          options={(["after_plan", "before_plan", "buyer"] as const).map((v) => ({
            value: v,
            label: t(`ai_quota.consume_${v}`),
          }))}
          onChange={setConsume}
        />
        <LabeledSelect
          label={t("ai_quota.pack_starts")}
          value={starts}
          options={(["purchase", "first_use"] as const).map((v) => ({ value: v, label: t(`ai_quota.starts_${v}`) }))}
          onChange={setStarts}
        />
        <LabeledSelect
          label={t("ai_quota.pack_windows")}
          value={windows}
          options={(["free", "only_5h"] as const).map((v) => ({ value: v, label: t(`ai_quota.windows_${v}`) }))}
          onChange={setWindows}
        />
      </div>
      <div className="flex items-center gap-2">
        <Switch size="sm" checked={memberCap} onCheckedChange={setMemberCap} aria-label={t("ai_quota.pack_member")} />
        <span className="text-body-xs-regular text-secondary">{t("ai_quota.pack_member")}</span>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-body-xs-regular text-tertiary">{t("ai_quota.pack_plans")}</span>
        {plans.map((plan) => (
          <label key={plan.code} className="flex items-center gap-1 text-body-xs-regular text-secondary">
            <input
              type="checkbox"
              checked={chosen.includes(plan.code)}
              onChange={(event) =>
                setChosen((current) =>
                  event.target.checked ? [...current, plan.code] : current.filter((code) => code !== plan.code)
                )
              }
            />
            {plan.name}
          </label>
        ))}
      </div>
      <div className="flex gap-2">
        <Button
          variant="primary"
          stretch="auto"
          size="md"
          label={t("common.save_changes")}
          disabled={!text.name.trim() || !text.tokens || !text.price_toman}
          onClick={save}
        />
        <Button variant="secondary" stretch="auto" size="md" label={t("common.cancel")} onClick={onCancel} />
      </div>
      {message && <p className="text-body-xs-regular text-secondary">{message}</p>}
    </div>
  );
}
