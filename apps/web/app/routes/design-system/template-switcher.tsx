/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { DESIGN_SYSTEM_TEMPLATES, isDesignSystemTemplateId } from "@/helpers/design-system-templates";
import type { TDesignSystemTemplateId } from "@/helpers/design-system-templates";

type TTemplateSwitcherProps = {
  value: TDesignSystemTemplateId;
  onChange: (next: TDesignSystemTemplateId) => void;
};

/** Picks the UI kit template that the design-system page and the playground render with. */
export function TemplateSwitcher({ value, onChange }: TTemplateSwitcherProps) {
  const selected = DESIGN_SYSTEM_TEMPLATES.find((template) => template.id === value);

  return (
    <div className="flex items-center gap-2">
      <select
        aria-label="UI kit template"
        title={selected?.description}
        value={value}
        onChange={(event) => {
          if (isDesignSystemTemplateId(event.target.value)) onChange(event.target.value);
        }}
        className="h-8 rounded-md border border-subtle bg-surface-1 px-2 text-12 text-primary outline-none focus-visible:border-accent-strong"
      >
        {DESIGN_SYSTEM_TEMPLATES.map((template) => (
          <option key={template.id} value={template.id}>
            {template.label}
          </option>
        ))}
      </select>
    </div>
  );
}
