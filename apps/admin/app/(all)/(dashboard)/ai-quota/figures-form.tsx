/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import type { TAIQuotaWindow } from "@plane/types";

import { useAdminLanguage } from "@/hooks/use-admin-language";
import { getErrorMessage } from "../billing/utils";
import { AI_WINDOWS, toTokens } from "./shared";

type TProps = {
  values: Record<TAIQuotaWindow, number | null>;
  placeholder?: string;
  onSave: (values: Record<TAIQuotaWindow, number | null>) => Promise<unknown>;
};

/** One box per window and a save button. */
export function FiguresForm({ values, placeholder, onSave }: TProps) {
  const { t } = useAdminLanguage();
  const [draft, setDraft] = useState<Partial<Record<TAIQuotaWindow, string>>>({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const save = async () => {
    setBusy(true);
    setMessage(null);
    const next = { ...values };
    for (const window of AI_WINDOWS) {
      const typed = draft[window];
      if (typed !== undefined) next[window] = toTokens(typed);
    }
    try {
      await onSave(next);
      setDraft({});
    } catch (error) {
      setMessage(getErrorMessage(error, t("ai_workers.save_failed")));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-wrap items-end gap-3">
      {AI_WINDOWS.map((window) => (
        <label key={window} className="flex w-40 flex-col gap-1">
          <span className="text-body-xs-regular text-tertiary">{t(`ai_quota.window_${window}`)}</span>
          <Input
            size="md"
            type="number"
            min={0}
            placeholder={placeholder}
            value={draft[window] ?? values[window]?.toString() ?? ""}
            onChange={(event) => setDraft((current) => ({ ...current, [window]: event.target.value }))}
          />
        </label>
      ))}
      <Button
        variant="secondary"
        stretch="auto"
        size="md"
        label={t("common.save_changes")}
        disabled={busy || Object.keys(draft).length === 0}
        onClick={save}
      />
      {message && <span className="w-full text-body-xs-regular text-secondary">{message}</span>}
    </div>
  );
}
