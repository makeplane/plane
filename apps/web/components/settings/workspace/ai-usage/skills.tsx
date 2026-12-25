/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
import { AISkillService } from "@plane/services";
import type { TAISkill, TAISkillDraft, TAIWorkspaceSkills } from "@plane/types";
// local imports
import { AISkillForm } from "./skill-form";

const service = new AISkillService();
const EMPTY: TAISkillDraft = { name: "", description: "", body: "", enabled: true };

type TEditing = { scope: "user" | "workspace"; skill?: TAISkill } | null;

/** The skills a member can use here; their own to write, and for managers the workspace's. */
export function AISkills({ workspaceSlug }: { workspaceSlug: string }) {
  const { t } = useTranslation();
  const { data, error, mutate } = useSWR<TAIWorkspaceSkills>(
    ["AI_SKILLS", workspaceSlug],
    () => service.list(workspaceSlug),
    { shouldRetryOnError: false }
  );
  const [editing, setEditing] = useState<TEditing>(null);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");

  // not part of the plan
  if (error || !data) return null;

  const run = async (request: () => Promise<TAIWorkspaceSkills>) => {
    setBusy(true);
    setFailure("");
    try {
      await mutate(await request(), { revalidate: false });
      setEditing(null);
    } catch (caught) {
      const reason = (caught as { error?: unknown })?.error;
      setFailure(typeof reason === "string" ? reason : t("assistant.skills.failed"));
    } finally {
      setBusy(false);
    }
  };

  const save = (draft: TAISkillDraft) => {
    const skill = editing?.skill;
    const scope = editing?.scope ?? "user";
    void run(() =>
      skill ? service.update(workspaceSlug, skill.id, draft) : service.create(workspaceSlug, scope, draft)
    );
  };

  const add = (scope: "user" | "workspace") => (
    <Button
      variant="secondary"
      stretch="auto"
      size="sm"
      label={t(scope === "user" ? "assistant.skills.add_mine" : "assistant.skills.add_workspace")}
      onClick={() => {
        setFailure("");
        setEditing({ scope });
      }}
    />
  );

  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h3 className="text-body-md-semibold text-primary">{t("assistant.skills.title")}</h3>
        <p className="text-body-xs-regular text-secondary">{t("assistant.skills.description")}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        {add("user")}
        {data.can_manage && add("workspace")}
      </div>
      {failure && <p className="text-body-xs-regular text-danger-primary">{failure}</p>}
      {editing && (
        <AISkillForm
          key={editing.skill?.id ?? editing.scope}
          initial={
            editing.skill
              ? {
                  name: editing.skill.name,
                  description: editing.skill.description,
                  body: editing.skill.body ?? "",
                  enabled: editing.skill.enabled,
                  forced: editing.skill.forced,
                  everyone: editing.skill.everyone,
                  members: editing.skill.members ?? [],
                }
              : EMPTY
          }
          members={editing.scope === "workspace" ? (data.members ?? []) : undefined}
          busy={busy}
          onSave={save}
          onCancel={() => setEditing(null)}
        />
      )}
      <div className="flex flex-col divide-y divide-subtle">
        {data.skills.map((skill) => (
          <div key={skill.id} className="flex items-start justify-between gap-3 py-2">
            <div className="flex min-w-0 flex-col">
              <span className="text-body-sm-medium text-primary">
                <bdi>{skill.name}</bdi>
                <span className="ms-2 text-caption-sm-regular text-tertiary">
                  {[
                    t(`assistant.skills.scope.${skill.scope}`),
                    skill.forced && t("assistant.skills.forced"),
                    !skill.enabled && t("assistant.skills.off"),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </span>
              <span dir="auto" className="line-clamp-2 text-body-xs-regular text-tertiary">
                {skill.description}
              </span>
            </div>
            {skill.editable && (
              <div className="flex shrink-0 gap-1">
                <Button
                  variant="ghost"
                  stretch="auto"
                  size="sm"
                  label={t("assistant.skills.edit")}
                  onClick={() => setEditing({ scope: skill.scope === "workspace" ? "workspace" : "user", skill })}
                />
                <Button
                  variant="ghost"
                  stretch="auto"
                  size="sm"
                  label={t("assistant.delete")}
                  disabled={busy}
                  onClick={() => {
                    if (window.confirm(t("assistant.skills.delete_confirm", { name: skill.name })))
                      void run(() => service.remove(workspaceSlug, skill.id));
                  }}
                />
              </div>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}
