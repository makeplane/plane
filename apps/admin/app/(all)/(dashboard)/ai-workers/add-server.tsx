/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import type { TAIWorkerAdded } from "@plane/types";
import { copyTextToClipboard } from "@plane/utils";

import { useAdminLanguage } from "@/hooks/use-admin-language";
import { getErrorMessage } from "../billing/utils";
import { aiWorkerService } from "./shared";

export function AddServer({ onAdded }: { onAdded: () => Promise<unknown> }) {
  const { t } = useAdminLanguage();
  const [name, setName] = useState("");
  const [added, setAdded] = useState<TAIWorkerAdded | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const add = async () => {
    setBusy(true);
    setMessage(null);
    try {
      setAdded(await aiWorkerService.add(name.trim()));
      setName("");
      await onAdded();
    } catch (error) {
      setMessage(getErrorMessage(error, t("ai_workers.save_failed")));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-3">
      <div className="flex max-w-lg items-center gap-2">
        <Input
          size="lg"
          value={name}
          maxLength={80}
          placeholder={t("ai_workers.name_placeholder")}
          aria-label={t("ai_workers.name_placeholder")}
          onChange={(event) => setName(event.target.value)}
        />
        <Button
          variant="primary"
          stretch="auto"
          size="lg"
          label={t("ai_workers.add")}
          disabled={busy || !name.trim()}
          onClick={add}
        />
      </div>
      {added && (
        <div className="rounded-custom flex flex-col gap-2 border border-subtle p-3">
          <p className="text-body-xs-regular text-secondary">
            {t("ai_workers.command_hint", { name: added.worker.name })}
          </p>
          <code dir="ltr" className="text-body-xs-regular break-all text-primary select-all">
            {added.command}
          </code>
          <div>
            <Button
              variant="secondary"
              stretch="auto"
              size="sm"
              label={t("ai_workers.copy_command")}
              onClick={() =>
                copyTextToClipboard(added.command)
                  .then(() => setMessage(t("common.copied")))
                  .catch(() => setMessage(t("common.copy_failed")))
              }
            />
          </div>
        </div>
      )}
      {message && <p className="text-body-xs-regular text-secondary">{message}</p>}
    </div>
  );
}
