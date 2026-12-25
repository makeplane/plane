/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Input } from "@makeplane/propel/components/input";
import { Switch } from "@makeplane/propel/components/switch";
import type { TAIModel } from "@plane/types";

import { useAdminLanguage } from "@/hooks/use-admin-language";

export type TModelDraft = {
  model_id: string;
  label: string;
  context_length: string;
  max_output: string;
  supports_tools: boolean;
  supports_vision: boolean;
  supports_video: boolean;
  supports_documents: boolean;
  enabled: boolean;
};

export const newDraft = (model?: TAIModel): TModelDraft => ({
  model_id: model?.model_id ?? "",
  label: model?.label ?? "",
  context_length: String(model?.context_length ?? 64000),
  max_output: String(model?.max_output ?? 4096),
  supports_tools: model?.supports_tools ?? true,
  supports_vision: model?.supports_vision ?? false,
  supports_video: model?.supports_video ?? false,
  supports_documents: model?.supports_documents ?? false,
  enabled: model?.enabled ?? true,
});

export const draftPayload = (draft: TModelDraft) => ({
  ...draft,
  model_id: draft.model_id.trim(),
  label: draft.label.trim(),
  context_length: Number(draft.context_length),
  max_output: Number(draft.max_output),
});

const SWITCHES = [
  ["supports_tools", "ai_providers.tools"],
  ["supports_vision", "ai_providers.vision"],
  ["supports_video", "ai_providers.video"],
  ["supports_documents", "ai_providers.documents"],
  ["enabled", "ai_providers.enabled"],
] as const;

export function ModelFields({ value, onChange }: { value: TModelDraft; onChange: (value: TModelDraft) => void }) {
  const { t } = useAdminLanguage();
  const set = (change: Partial<TModelDraft>) => onChange({ ...value, ...change });

  const field = (label: string, input: React.ReactNode) => (
    <label className="flex flex-col gap-1">
      <span className="text-body-xs-medium text-secondary">{label}</span>
      {input}
    </label>
  );

  return (
    <div className="flex flex-col gap-3">
      <div className="grid gap-3 md:grid-cols-2">
        {field(
          t("ai_providers.model_id"),
          <Input
            size="lg"
            dir="ltr"
            autoComplete="off"
            placeholder="deepseek-chat"
            value={value.model_id}
            onChange={(e) => set({ model_id: e.target.value })}
          />
        )}
        {field(
          t("ai_providers.label"),
          <Input
            size="lg"
            autoComplete="off"
            maxLength={80}
            placeholder={t("ai_providers.label_hint")}
            value={value.label}
            onChange={(e) => set({ label: e.target.value })}
          />
        )}
        {field(
          t("ai_providers.context_length"),
          <Input
            size="lg"
            type="number"
            min={1000}
            value={value.context_length}
            onChange={(e) => set({ context_length: e.target.value })}
          />
        )}
        {field(
          t("ai_providers.max_output"),
          <Input
            size="lg"
            type="number"
            min={1}
            value={value.max_output}
            onChange={(e) => set({ max_output: e.target.value })}
          />
        )}
      </div>
      <div className="flex flex-wrap gap-x-6 gap-y-2">
        {SWITCHES.map(([key, label]) => (
          <div key={key} className="flex items-center gap-2">
            <Switch
              size="sm"
              checked={value[key]}
              onCheckedChange={(checked) => set({ [key]: checked })}
              aria-label={t(label)}
            />
            <span className="text-body-xs-regular text-secondary">{t(label)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
