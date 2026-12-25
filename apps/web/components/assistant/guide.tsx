/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";

const TOPICS = [
  "what",
  "ask",
  "approve",
  "modes",
  "model",
  "tokens",
  "plan",
  "draft",
  "skills",
  "rules",
  "memory",
  "web",
  "privacy",
  "quota",
  "admin",
] as const;

export function AssistantGuide() {
  const { t } = useTranslation();

  return (
    <div className="flex flex-col gap-2 overflow-y-auto p-3">
      {TOPICS.map((topic) => (
        <details key={topic} className="rounded-lg border border-subtle px-3 py-2" open={topic === "what"}>
          <summary className="cursor-pointer text-body-sm-medium text-primary">
            {t(`assistant.guide.${topic}_q`)}
          </summary>
          <p className="pt-2 text-body-xs-regular whitespace-pre-line text-secondary">
            {t(`assistant.guide.${topic}_a`)}
          </p>
        </details>
      ))}
    </div>
  );
}
