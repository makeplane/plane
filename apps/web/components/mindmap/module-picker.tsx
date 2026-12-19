/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";

export type TPickerModule = { id: string; name: string };

type Props = {
  modules: TPickerModule[];
  activeIndex: number;
  onPick: (moduleId: string) => void;
};

/** Dropdown under a node while the `!` trigger is active. Empty list shows an empty state. */
export function ModulePicker({ modules, activeIndex, onPick }: Props) {
  const { t } = useTranslation();
  return (
    <div
      role="listbox"
      className="absolute start-0 top-full z-20 mt-1 max-h-48 w-full overflow-y-auto rounded-md border border-subtle bg-surface-1 p-1 shadow-raised-200"
    >
      {modules.length === 0 ? (
        <p className="px-2 py-1 text-11 text-tertiary">{t("mindmap.no_modules")}</p>
      ) : (
        modules.map((module, index) => (
          <button
            key={module.id}
            type="button"
            role="option"
            aria-selected={index === activeIndex}
            // keep focus (and the caret) in the text input
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => onPick(module.id)}
            className={`block w-full truncate rounded-sm px-2 py-1 text-start text-12 ${
              index === activeIndex ? "bg-layer-1-hover text-primary" : "text-secondary"
            }`}
          >
            {module.name}
          </button>
        ))
      )}
    </div>
  );
}
