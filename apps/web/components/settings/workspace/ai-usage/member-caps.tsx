/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import { useTranslation } from "@plane/i18n";
import type { TAICap, TAIWorkspaceUsage } from "@plane/types";
// local imports
import { AI_WINDOWS, aiQuotaService } from "./shared";

type TMember = NonNullable<TAIWorkspaceUsage["members"]>[number];

type TRowProps = {
  name: string;
  detail: string;
  cap: TAICap;
  onSave: (cap: TAICap) => Promise<void>;
};

function CapRow({ name, detail, cap, onSave }: TRowProps) {
  const { t } = useTranslation();
  const [draft, setDraft] = useState<Partial<Record<keyof TAICap, string>>>({});
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const changed = Object.keys(draft).length > 0;

  const save = async () => {
    setBusy(true);
    setFailed(false);
    const next = { ...cap };
    for (const [key, value] of Object.entries(draft) as [keyof TAICap, string][])
      next[key] = value.trim() === "" ? null : Math.max(0, Math.floor(Number(value)));
    try {
      await onSave(next);
      setDraft({});
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-wrap items-end justify-between gap-3 py-3">
      <div className="flex min-w-40 flex-1 flex-col">
        <span className="text-body-sm-medium text-primary">{name}</span>
        <span className="text-body-xs-regular text-tertiary">{detail}</span>
      </div>
      {AI_WINDOWS.map((window) => {
        const key = `tokens_${window}` as const;
        return (
          <label key={window} className="flex w-32 flex-col gap-1">
            <span className="text-body-xs-regular text-tertiary">
              {t(`workspace_settings.settings.ai_usage.window_${window}`)}
            </span>
            <Input
              size="md"
              type="number"
              min={0}
              placeholder={t("workspace_settings.settings.ai_usage.no_cap")}
              value={draft[key] ?? cap[key]?.toString() ?? ""}
              onChange={(event) => setDraft((current) => ({ ...current, [key]: event.target.value }))}
            />
          </label>
        );
      })}
      <Button
        variant="secondary"
        size="md"
        stretch="auto"
        label={t("save")}
        disabled={!changed || busy}
        onClick={save}
      />
      {failed && (
        <span className="w-full text-body-xs-regular text-secondary">
          {t("workspace_settings.settings.ai_usage.save_failed")}
        </span>
      )}
    </div>
  );
}

type TProps = {
  workspaceSlug: string;
  defaultCap: TAICap;
  members: TMember[];
  onChanged: () => Promise<unknown>;
};

export function AIMemberCaps({ workspaceSlug, defaultCap, members, onChanged }: TProps) {
  const { t, currentLocale } = useTranslation();
  const number = (value: number) => new Intl.NumberFormat(currentLocale).format(value);
  const save = (member: string | null) => async (cap: TAICap) => {
    await aiQuotaService.setMemberCap(workspaceSlug, member, cap);
    await onChanged();
  };

  return (
    <section className="flex flex-col gap-1">
      <h4 className="text-h6-medium text-primary">{t("workspace_settings.settings.ai_usage.caps")}</h4>
      <p className="text-body-xs-regular text-tertiary">{t("workspace_settings.settings.ai_usage.caps_hint")}</p>
      <div className="flex flex-col divide-y divide-subtle">
        <CapRow
          name={t("workspace_settings.settings.ai_usage.everyone")}
          detail={t("workspace_settings.settings.ai_usage.everyone_hint")}
          cap={defaultCap}
          onSave={save(null)}
        />
        {members.map((member) => (
          <CapRow
            key={member.id}
            name={member.name}
            detail={t("workspace_settings.settings.ai_usage.member_used", {
              daily: number(member.used.daily),
              weekly: number(member.used.weekly),
            })}
            cap={member.cap}
            onSave={save(member.id)}
          />
        ))}
      </div>
    </section>
  );
}
