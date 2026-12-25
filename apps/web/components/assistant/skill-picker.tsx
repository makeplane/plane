/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import type { TAIChatSkill } from "@plane/types";
// local imports
import { ComposerPopover } from "./popover";

export const MAX_CHOSEN = 3;

type TProps = { skills: TAIChatSkill[]; chosen: string[]; onChange: (chosen: string[]) => void };

/** The skills of this chat: the workspace's forced ones, and up to three the user picks. */
export function AssistantSkillPicker({ skills, chosen, onChange }: TProps) {
  const { t, currentLocale } = useTranslation();
  if (skills.length === 0) return null;

  const active = skills.filter((skill) => skill.forced || chosen.includes(skill.id));
  const number = new Intl.NumberFormat(currentLocale).format;

  return (
    <ComposerPopover
      label={t("assistant.skills.pick")}
      trigger={
        <span>
          {t("assistant.skills.title")}
          {active.length > 0 && ` (${number(active.length)})`}
        </span>
      }
    >
      <span className="text-tertiary">{t("assistant.skills.pick_hint", { max: number(MAX_CHOSEN) })}</span>
      {skills.map((skill) => {
        const checked = skill.forced || chosen.includes(skill.id);
        return (
          <label key={skill.id} className="flex items-start gap-2">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={checked}
              disabled={skill.forced || (!checked && chosen.length >= MAX_CHOSEN)}
              onChange={() => onChange(checked ? chosen.filter((id) => id !== skill.id) : [...chosen, skill.id])}
            />
            <span className="flex min-w-0 flex-col">
              <span className="text-body-xs-semibold text-primary">
                <bdi>{skill.name}</bdi>
                <span className="ms-1.5 text-caption-sm-regular text-tertiary">
                  {t(skill.forced ? "assistant.skills.forced" : `assistant.skills.scope.${skill.scope}`)}
                </span>
              </span>
              <span dir="auto" className="line-clamp-2 text-tertiary">
                {skill.description}
              </span>
            </span>
          </label>
        );
      })}
    </ComposerPopover>
  );
}
