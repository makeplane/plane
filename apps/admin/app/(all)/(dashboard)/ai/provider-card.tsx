/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import { Switch } from "@makeplane/propel/components/switch";
import type { TAIProvider } from "@plane/types";

import { useAdminLanguage } from "@/hooks/use-admin-language";
import { getErrorMessage } from "../billing/utils";
import { draftPayload, ModelFields, newDraft, type TModelDraft } from "./model-fields";
import { ModelRow } from "./model-row";
import { ProviderForm } from "./provider-form";
import { aiProviderService } from "./shared";

export function ProviderCard({ provider, onChanged }: { provider: TAIProvider; onChanged: () => Promise<unknown> }) {
  const { t } = useAdminLanguage();
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [draft, setDraft] = useState<TModelDraft | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const run = async (action: () => Promise<unknown>) => {
    setMessage(null);
    try {
      await action();
      await onChanged();
    } catch (error) {
      setMessage(getErrorMessage(error, t("ai_workers.save_failed")));
    } finally {
      setDeleting(false);
    }
  };

  const addModel = () =>
    run(async () => {
      if (!draft) return;
      await aiProviderService.addModel(provider.id, {
        ...draftPayload(draft),
        default_rank: provider.models.length + 1,
      });
      setDraft(null);
    });

  return (
    <div className="rounded-custom flex flex-col gap-3 border border-subtle p-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-col gap-1">
          <div className="flex items-center gap-2">
            <span className="text-body-sm-semibold text-primary">{provider.name}</span>
            {!provider.has_key && <Badge size="xs" variant="warning" label={t("ai_providers.no_key")} />}
          </div>
          <span dir="ltr" className="self-start text-body-xs-regular text-tertiary">
            {provider.base_url}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="secondary"
            stretch="auto"
            size="sm"
            label={t("common.edit")}
            onClick={() => setEditing((value) => !value)}
          />
          <Button
            variant="danger-outline"
            stretch="auto"
            size="sm"
            label={t(deleting ? "ai_workers.delete_confirm" : "ai_workers.delete")}
            onClick={() => (deleting ? run(() => aiProviderService.remove(provider.id)) : setDeleting(true))}
          />
          <Switch
            size="sm"
            checked={provider.enabled}
            onCheckedChange={(enabled) => run(() => aiProviderService.update(provider.id, { enabled }))}
            aria-label={provider.name}
          />
        </div>
      </div>

      {editing && (
        <ProviderForm
          provider={provider}
          onCancel={() => setEditing(false)}
          onSave={async (data) => {
            await aiProviderService.update(provider.id, data);
            await onChanged();
            setEditing(false);
          }}
        />
      )}

      <div className="flex flex-col divide-y divide-subtle">
        {provider.models.map((model) => (
          <ModelRow key={model.id} model={model} onChanged={onChanged} />
        ))}
      </div>

      {draft ? (
        <div className="flex max-w-2xl flex-col gap-3 rounded-md border border-subtle p-3">
          <ModelFields value={draft} onChange={setDraft} />
          <div className="flex items-center gap-2">
            <Button
              variant="primary"
              stretch="auto"
              size="sm"
              label={t("ai_providers.add_model")}
              disabled={!draft.model_id.trim()}
              onClick={addModel}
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
      ) : (
        <div>
          <Button
            variant="secondary"
            stretch="auto"
            size="sm"
            label={t("ai_providers.add_model")}
            onClick={() => setDraft(newDraft())}
          />
        </div>
      )}
      {message && <p className="text-body-xs-regular text-secondary">{message}</p>}
    </div>
  );
}
