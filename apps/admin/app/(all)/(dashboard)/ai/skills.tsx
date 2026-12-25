/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { AISkillService } from "@plane/services";
import type { TAISkill, TAISkillDraft } from "@plane/types";
// hooks
import { useAdminLanguage } from "@/hooks/use-admin-language";

const service = new AISkillService();
const EMPTY: TAISkillDraft = { name: "", description: "", body: "", enabled: true };
const FIELD =
  "w-full rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm-regular text-primary outline-none focus:border-accent-strong";

/** The skills of every workspace: the shipped ones, and those the instance admin writes. */
export function AISkills() {
  const { t } = useAdminLanguage();
  const { data, mutate } = useSWR("INSTANCE_AI_SKILLS", () => service.instanceList());
  const [editing, setEditing] = useState<{ id?: string; draft: TAISkillDraft } | null>(null);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");

  const run = async (request: () => Promise<{ skills: TAISkill[] }>) => {
    setBusy(true);
    setFailure("");
    try {
      await mutate(await request(), { revalidate: false });
      setEditing(null);
    } catch (error) {
      const reason = (error as { error?: unknown })?.error;
      setFailure(typeof reason === "string" ? reason : t("ai_skills.failed"));
    } finally {
      setBusy(false);
    }
  };

  const set = (changes: Partial<TAISkillDraft>) =>
    setEditing((value) => value && { ...value, draft: { ...value.draft, ...changes } });

  return (
    <section className="flex flex-col gap-3">
      <div className="flex items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h3 className="text-body-md-semibold text-primary">{t("ai_skills.title")}</h3>
          <p className="text-body-xs-regular text-secondary">{t("ai_skills.description")}</p>
        </div>
        <Button
          variant="secondary"
          stretch="auto"
          size="sm"
          label={t("ai_skills.add")}
          onClick={() => setEditing({ draft: EMPTY })}
        />
      </div>
      {failure && <p className="text-body-xs-regular text-danger-primary">{failure}</p>}
      {editing && (
        <form
          className="flex flex-col gap-2 rounded-lg border border-subtle p-3"
          onSubmit={(event) => {
            event.preventDefault();
            const { id, draft } = editing;
            void run(() => (id ? service.instanceUpdate(id, draft) : service.instanceCreate(draft)));
          }}
        >
          <input
            className={FIELD}
            dir="auto"
            required
            maxLength={64}
            value={editing.draft.name}
            placeholder={t("ai_skills.name")}
            aria-label={t("ai_skills.name")}
            onChange={(event) => set({ name: event.target.value })}
          />
          <input
            className={FIELD}
            dir="auto"
            maxLength={500}
            value={editing.draft.description}
            placeholder={t("ai_skills.about")}
            aria-label={t("ai_skills.about")}
            onChange={(event) => set({ description: event.target.value })}
          />
          <textarea
            className={FIELD}
            dir="auto"
            required
            rows={10}
            maxLength={30000}
            value={editing.draft.body}
            placeholder={t("ai_skills.body")}
            aria-label={t("ai_skills.body")}
            onChange={(event) => set({ body: event.target.value })}
          />
          <label className="flex items-center gap-2 text-body-sm-regular text-primary">
            <input
              type="checkbox"
              checked={editing.draft.enabled}
              onChange={(event) => set({ enabled: event.target.checked })}
            />
            {t("ai_skills.enabled")}
          </label>
          <div className="flex gap-2">
            <Button
              type="submit"
              variant="primary"
              stretch="auto"
              size="sm"
              label={t("ai_skills.save")}
              disabled={busy}
            />
            <Button
              type="button"
              variant="secondary"
              stretch="auto"
              size="sm"
              label={t("ai_skills.cancel")}
              onClick={() => setEditing(null)}
            />
          </div>
        </form>
      )}
      <div className="flex flex-col divide-y divide-subtle">
        {data?.skills.map((skill) => (
          <div key={skill.id} className="flex items-start justify-between gap-3 py-2">
            <div className="flex min-w-0 flex-col">
              <span className="text-body-sm-medium text-primary">
                <bdi>{skill.name}</bdi>
                <span className="ms-2 text-caption-sm-regular text-tertiary">
                  {t(skill.scope === "system" ? "ai_skills.system" : "ai_skills.instance")}
                  {!skill.enabled && ` · ${t("ai_skills.off")}`}
                </span>
              </span>
              <span dir="auto" className="line-clamp-2 text-body-xs-regular text-tertiary">
                {skill.description}
              </span>
            </div>
            {skill.scope === "instance" && (
              <div className="flex shrink-0 gap-1">
                <Button
                  variant="ghost"
                  stretch="auto"
                  size="sm"
                  label={t("ai_skills.edit")}
                  onClick={() =>
                    setEditing({
                      id: skill.id,
                      draft: {
                        name: skill.name,
                        description: skill.description,
                        body: skill.body ?? "",
                        enabled: skill.enabled,
                      },
                    })
                  }
                />
                <Button
                  variant="ghost"
                  stretch="auto"
                  size="sm"
                  label={t("ai_skills.delete")}
                  disabled={busy}
                  onClick={() => {
                    if (window.confirm(t("ai_skills.delete_confirm"))) void run(() => service.instanceRemove(skill.id));
                  }}
                />
              </div>
            )}
          </div>
        ))}
      </div>
      <p className="text-body-xs-regular text-tertiary">{t("ai_skills.license")}</p>
    </section>
  );
}
