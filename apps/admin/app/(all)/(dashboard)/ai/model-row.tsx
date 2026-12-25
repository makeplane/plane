/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import { Switch } from "@makeplane/propel/components/switch";
import type { TAIModel, TAIModelPayload } from "@plane/types";

import { useBillingFormat } from "../billing/use-billing-format";
import { getErrorMessage } from "../billing/utils";
import { draftPayload, ModelFields, newDraft, type TModelDraft } from "./model-fields";
import { aiProviderService } from "./shared";

function RankInput({
  label,
  value,
  onSave,
}: {
  label: string;
  value: number | null;
  onSave: (value: number | null) => void;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const save = () => {
    if (draft === null) return;
    const next = draft === "" ? null : Number(draft);
    setDraft(null);
    if (next !== value) onSave(next);
  };
  return (
    <label className="flex items-center gap-1">
      <span className="text-body-xs-regular text-tertiary">{label}</span>
      <span className="w-16">
        <Input
          size="md"
          type="number"
          min={1}
          value={draft ?? (value === null ? "" : String(value))}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={save}
          onKeyDown={(e) => e.key === "Enter" && save()}
        />
      </span>
    </label>
  );
}

export function ModelRow({ model, onChanged }: { model: TAIModel; onChanged: () => Promise<unknown> }) {
  const { t, formatNumber } = useBillingFormat();
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [draft, setDraft] = useState<TModelDraft | null>(null);

  const save = () =>
    run(async () => {
      if (!draft) return;
      await aiProviderService.updateModel(model.id, draftPayload(draft));
      setDraft(null);
    });

  const abilities = [
    model.supports_tools && t("ai_providers.tools"),
    model.supports_vision && t("ai_providers.vision"),
    model.supports_video && t("ai_providers.video"),
    model.supports_documents && t("ai_providers.documents"),
  ].filter(Boolean);

  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      await onChanged();
    } catch (error) {
      setMessage(getErrorMessage(error, t("ai_workers.save_failed")));
    } finally {
      setBusy(false);
      setDeleting(false);
    }
  };
  const change = (data: TAIModelPayload) => run(() => aiProviderService.updateModel(model.id, data));

  const test = async () => {
    setBusy(true);
    setMessage(t("ai_workers.testing"));
    try {
      const result = await aiProviderService.testModel(model.id);
      setMessage(
        result.ok
          ? t("ai_providers.test_ok", { ms: formatNumber(result.ms), reply: result.reply ?? "" })
          : t("ai_workers.test_failed", { reason: result.error ?? "" })
      );
    } catch (error) {
      setMessage(getErrorMessage(error, t("ai_workers.save_failed")));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-1 py-2">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-48 flex-1 flex-col">
          <span className="text-body-sm-medium text-primary">{model.label || model.model_id}</span>
          {model.label && (
            <span dir="ltr" className="self-start text-body-xs-regular text-tertiary">
              {model.model_id}
            </span>
          )}
          <span className="text-body-xs-regular text-tertiary">
            {[
              t("ai_providers.model_limits", {
                context: formatNumber(model.context_length),
                output: formatNumber(model.max_output),
              }),
              ...abilities,
            ].join(" · ")}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <RankInput
            label={t("ai_providers.default_rank")}
            value={model.default_rank}
            onSave={(default_rank) => change({ default_rank })}
          />
          <RankInput
            label={t("ai_providers.small_rank")}
            value={model.small_rank}
            onSave={(small_rank) => change({ small_rank })}
          />
          <Button
            variant="secondary"
            stretch="auto"
            size="sm"
            label={t("common.edit")}
            onClick={() => setDraft((open) => (open ? null : newDraft(model)))}
          />
          <Button
            variant="secondary"
            stretch="auto"
            size="sm"
            label={t("ai_workers.test")}
            disabled={busy}
            onClick={test}
          />
          <Button
            variant="danger-outline"
            stretch="auto"
            size="sm"
            label={t(deleting ? "ai_workers.delete_confirm" : "ai_workers.delete")}
            disabled={busy}
            onClick={() => (deleting ? run(() => aiProviderService.removeModel(model.id)) : setDeleting(true))}
          />
          <Switch
            size="sm"
            checked={model.enabled}
            disabled={busy}
            onCheckedChange={(enabled) => change({ enabled })}
            aria-label={model.model_id}
          />
        </div>
      </div>
      {draft && (
        <div className="flex max-w-2xl flex-col gap-3 rounded-md border border-subtle p-3">
          <ModelFields value={draft} onChange={setDraft} />
          <div className="flex items-center gap-2">
            <Button
              variant="primary"
              stretch="auto"
              size="sm"
              label={t("common.save_changes")}
              disabled={busy || !draft.model_id.trim()}
              onClick={save}
            />
            <Button
              variant="secondary"
              stretch="auto"
              size="sm"
              label={t("common.cancel")}
              onClick={() => setDraft(null)}
            />
          </div>
        </div>
      )}
      {message && <p className="text-body-xs-regular text-secondary">{message}</p>}
    </div>
  );
}
