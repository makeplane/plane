/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { Switch } from "@makeplane/propel/components/switch";
import { useTranslation } from "@plane/i18n";
import type { TAIModelAccess } from "@plane/types";
import { aiModelService } from "@/components/ai/use-chosen-model";

/** The two switches a workspace's managers have: a model for everyone, and a model for one member. */
export function AIModelAccess({ workspaceSlug }: { workspaceSlug: string }) {
  const { t } = useTranslation();
  const key = ["AI_MODEL_ACCESS", workspaceSlug];
  const { data, error, mutate } = useSWR<TAIModelAccess>(key, () => aiModelService.access(workspaceSlug), {
    shouldRetryOnError: false,
  });
  const [memberId, setMemberId] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const text = (name: string) => t(`workspace_settings.settings.ai_usage.models.${name}`);

  // not part of the plan, or not this person's to manage
  if (error) return null;
  if (!data) return null;

  const member = data.members.find((row) => row.id === memberId);

  const change = async (model: string, allowed: boolean, memberOf?: string) => {
    setBusy(true);
    setFailed(false);
    try {
      await mutate(await aiModelService.setAllowed(workspaceSlug, model, allowed, memberOf), { revalidate: false });
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  const row = (id: string, label: string, note: string, checked: boolean, disabled: boolean, memberOf?: string) => (
    <div key={id} className="flex items-center justify-between gap-3 py-2">
      <div className="flex min-w-0 flex-col">
        <span className="truncate text-body-sm-medium text-primary">{label}</span>
        {note && <span className="text-body-xs-regular text-tertiary">{note}</span>}
      </div>
      <Switch
        size="sm"
        checked={checked}
        disabled={busy || disabled}
        onCheckedChange={(value) => change(id, value, memberOf)}
        aria-label={label}
      />
    </div>
  );

  const abilities = (model: TAIModelAccess["models"][number]) =>
    [
      model.supports_tools && text("tools"),
      model.supports_vision && t("assistant.model.vision"),
      model.supports_video && t("assistant.model.video"),
      model.supports_documents && t("assistant.model.documents"),
    ]
      .filter(Boolean)
      .join(" · ");

  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h3 className="text-body-md-semibold text-primary">{text("title")}</h3>
        <p className="text-body-xs-regular text-secondary">{text("description")}</p>
      </div>
      {data.models.length === 0 ? (
        <p className="text-body-sm-regular text-tertiary">{text("none")}</p>
      ) : (
        <>
          <h4 className="text-body-sm-semibold text-secondary">{text("workspace")}</h4>
          <div className="flex flex-col divide-y divide-subtle">
            {data.models.map((model) => row(model.id, model.label, abilities(model), model.allowed, false))}
          </div>
          <h4 className="text-body-sm-semibold text-secondary">{text("member")}</h4>
          <select
            className="max-w-sm rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm-regular text-primary"
            aria-label={text("member")}
            value={memberId}
            onChange={(event) => setMemberId(event.target.value)}
          >
            <option value="">{text("choose_member")}</option>
            {data.members.map((item) => (
              <option key={item.id} value={item.id}>
                {item.blocked.length ? `${item.name} — ${text("limited")}` : item.name}
              </option>
            ))}
          </select>
          {member && (
            <div className="flex flex-col divide-y divide-subtle">
              {data.models.map((model) =>
                // a model off for the whole workspace cannot be given back to one member
                row(
                  model.id,
                  model.label,
                  model.allowed ? abilities(model) : text("off_for_workspace"),
                  model.allowed && !member.blocked.includes(model.id),
                  !model.allowed,
                  member.id
                )
              )}
            </div>
          )}
        </>
      )}
      {failed && <p className="text-body-xs-regular text-danger-primary">{text("save_failed")}</p>}
    </section>
  );
}
