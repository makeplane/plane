/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
import type { TAISkillDraft } from "@plane/types";

const FIELD =
  "w-full rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm-regular text-primary outline-none focus:border-accent-strong";

type TProps = {
  initial: TAISkillDraft;
  /** the members a workspace skill may be given to; absent for a personal skill */
  members?: { id: string; name: string }[];
  busy: boolean;
  onSave: (draft: TAISkillDraft) => void;
  onCancel: () => void;
};

export function AISkillForm({ initial, members, busy, onSave, onCancel }: TProps) {
  const { t } = useTranslation();
  const [draft, setDraft] = useState(initial);
  const set = (changes: Partial<TAISkillDraft>) => setDraft((value) => ({ ...value, ...changes }));
  const given = draft.members ?? [];

  const toggle = (label: string, checked: boolean, onChange: (value: boolean) => void) => (
    <label className="flex items-center gap-2 text-body-sm-regular text-primary">
      <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} />
      {label}
    </label>
  );

  return (
    <form
      className="flex flex-col gap-2 rounded-lg border border-subtle p-3"
      onSubmit={(event) => {
        event.preventDefault();
        onSave(draft);
      }}
    >
      <input
        className={FIELD}
        dir="auto"
        required
        maxLength={64}
        value={draft.name}
        placeholder={t("assistant.skills.name")}
        aria-label={t("assistant.skills.name")}
        onChange={(event) => set({ name: event.target.value })}
      />
      <input
        className={FIELD}
        dir="auto"
        maxLength={500}
        value={draft.description}
        placeholder={t("assistant.skills.about")}
        aria-label={t("assistant.skills.about")}
        onChange={(event) => set({ description: event.target.value })}
      />
      <textarea
        className={FIELD}
        dir="auto"
        required
        rows={8}
        maxLength={30000}
        value={draft.body}
        placeholder={t("assistant.skills.body")}
        aria-label={t("assistant.skills.body")}
        onChange={(event) => set({ body: event.target.value })}
      />
      {toggle(t("assistant.skills.enabled"), draft.enabled, (enabled) => set({ enabled }))}
      {members && (
        <>
          {toggle(t("assistant.skills.force"), !!draft.forced, (forced) => set({ forced }))}
          {toggle(t("assistant.skills.everyone"), draft.everyone !== false, (everyone) => set({ everyone }))}
          {draft.everyone === false && (
            <div className="flex max-h-40 flex-col gap-1 overflow-y-auto ps-4">
              {members.map((member) => (
                <div key={member.id}>
                  {toggle(member.name, given.includes(member.id), (checked) =>
                    set({ members: checked ? [...given, member.id] : given.filter((id) => id !== member.id) })
                  )}
                </div>
              ))}
            </div>
          )}
        </>
      )}
      <div className="flex gap-2">
        <Button
          type="submit"
          variant="primary"
          stretch="auto"
          size="sm"
          label={t("assistant.skills.save")}
          disabled={busy}
        />
        <Button
          type="button"
          variant="secondary"
          stretch="auto"
          size="sm"
          label={t("assistant.skills.cancel")}
          onClick={onCancel}
        />
      </div>
    </form>
  );
}
