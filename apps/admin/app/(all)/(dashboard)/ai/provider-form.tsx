/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import { Switch } from "@makeplane/propel/components/switch";
import type { TAIProvider, TAIProviderPayload } from "@plane/types";

import { useAdminLanguage } from "@/hooks/use-admin-language";
import { getErrorMessage } from "../billing/utils";

type TProps = {
  provider?: TAIProvider;
  onSave: (data: TAIProviderPayload) => Promise<unknown>;
  onCancel: () => void;
};

export function ProviderForm({ provider, onSave, onCancel }: TProps) {
  const { t } = useAdminLanguage();
  const [name, setName] = useState(provider?.name ?? "");
  const [baseUrl, setBaseUrl] = useState(provider?.base_url ?? "");
  const [apiKey, setApiKey] = useState("");
  const [allowInternal, setAllowInternal] = useState(provider?.allow_internal ?? false);
  const [concurrency, setConcurrency] = useState(String(provider?.max_concurrency ?? 8));
  const [rate, setRate] = useState(String(provider?.requests_per_minute ?? 0));
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const save = async () => {
    setBusy(true);
    setMessage(null);
    try {
      await onSave({
        name: name.trim(),
        base_url: baseUrl.trim(),
        ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
        allow_internal: allowInternal,
        max_concurrency: Number(concurrency),
        requests_per_minute: Number(rate),
      });
    } catch (error) {
      setMessage(getErrorMessage(error, t("ai_workers.save_failed")));
      setBusy(false);
    }
  };

  const field = (label: string, input: React.ReactNode) => (
    <label className="flex flex-col gap-1">
      <span className="text-body-xs-medium text-secondary">{label}</span>
      {input}
    </label>
  );

  return (
    <div className="flex max-w-2xl flex-col gap-3">
      <div className="grid gap-3 md:grid-cols-2">
        {field(t("ai_providers.name"), <Input size="lg" value={name} onChange={(e) => setName(e.target.value)} />)}
        {field(
          t("ai_providers.base_url"),
          <Input
            size="lg"
            dir="ltr"
            placeholder="https://api.deepseek.com"
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
          />
        )}
        {field(
          t("ai_providers.api_key"),
          <Input
            size="lg"
            dir="ltr"
            type="password"
            autoComplete="off"
            placeholder={provider?.has_key ? t("ai_providers.key_kept") : ""}
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
          />
        )}
        {field(
          t("ai_providers.concurrency"),
          <Input size="lg" type="number" min={1} value={concurrency} onChange={(e) => setConcurrency(e.target.value)} />
        )}
        {field(
          t("ai_providers.rate"),
          <Input size="lg" type="number" min={0} value={rate} onChange={(e) => setRate(e.target.value)} />
        )}
      </div>
      <div className="flex items-center gap-2">
        <Switch
          size="sm"
          checked={allowInternal}
          onCheckedChange={setAllowInternal}
          aria-label={t("ai_providers.allow_internal")}
        />
        <span className="text-body-xs-regular text-secondary">{t("ai_providers.allow_internal")}</span>
      </div>
      <div className="flex items-center gap-2">
        <Button
          variant="primary"
          stretch="auto"
          size="lg"
          label={t("common.save_changes")}
          disabled={busy || !name.trim() || !baseUrl.trim()}
          onClick={save}
        />
        <Button variant="secondary" stretch="auto" size="lg" label={t("common.cancel")} onClick={onCancel} />
      </div>
      {message && <p className="text-body-xs-regular text-secondary">{message}</p>}
    </div>
  );
}
