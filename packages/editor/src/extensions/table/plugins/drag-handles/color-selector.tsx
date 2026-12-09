/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Editor } from "@tiptap/core";
// plane imports
import { Collapsible } from "@makeplane/propel/components/collapsible";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/elements/icon-button";
import { MenuLabel, MenuLabelTitle } from "@makeplane/propel/elements/menu";
import { DeactivatedOutline, PaletteOutline } from "@makeplane/propel/icons";
// constants
import { COLORS_LIST } from "@/constants/common";
import { CORE_EXTENSIONS } from "@/constants/extension";

type Props = {
  editor: Editor;
  onSelect: (color: string | null) => void;
};

const handleBackgroundColorChange = (editor: Editor, color: string | null) => {
  editor
    .chain()
    .focus()
    .updateAttributes(CORE_EXTENSIONS.TABLE_CELL, {
      background: color,
    })
    .run();
};

const handleTextColorChange = (editor: Editor, color: string | null) => {
  editor
    .chain()
    .focus()
    .updateAttributes(CORE_EXTENSIONS.TABLE_CELL, {
      textColor: color,
    })
    .run();
};

export function TableDragHandleDropdownColorSelector(props: Props) {
  const { editor, onSelect } = props;

  return (
    <Collapsible defaultOpen hug icon={<Icon icon={PaletteOutline} />} trigger="Color">
      <div className="pb-2">
        <div role="group" aria-label="Background colors">
          <MenuLabel>
            <MenuLabelTitle>Background colors</MenuLabelTitle>
          </MenuLabel>
          <div className="flex flex-wrap items-center gap-2 px-2 pt-1">
            {COLORS_LIST.map((color) => (
              <button
                key={color.key}
                type="button"
                aria-label={`${color.label} background color`}
                className="size-6 shrink-0 cursor-pointer rounded-sm border-xs border-subtle transition-opacity outline-none hover:opacity-60 focus-visible:ring-2 focus-visible:ring-accent-strong focus-visible:ring-offset-1"
                style={{
                  backgroundColor: color.backgroundColor,
                }}
                onClick={() => {
                  handleBackgroundColorChange(editor, color.backgroundColor);
                  onSelect(color.backgroundColor);
                }}
              />
            ))}
            <IconButton
              type="button"
              variant="secondary"
              size="sm"
              aria-label="Clear background color"
              onClick={() => {
                handleBackgroundColorChange(editor, null);
                onSelect(null);
              }}
            >
              <Icon icon={DeactivatedOutline} />
            </IconButton>
          </div>
        </div>
        <div role="group" aria-label="Text colors" className="pt-2">
          <MenuLabel>
            <MenuLabelTitle>Text colors</MenuLabelTitle>
          </MenuLabel>
          <div className="flex flex-wrap items-center gap-2 px-2 pt-1">
            {COLORS_LIST.map((color) => (
              <button
                key={color.key}
                type="button"
                aria-label={`${color.label} text color`}
                className="size-6 shrink-0 cursor-pointer rounded-sm border-xs border-subtle transition-opacity outline-none hover:opacity-60 focus-visible:ring-2 focus-visible:ring-accent-strong focus-visible:ring-offset-1"
                style={{
                  backgroundColor: color.textColor,
                }}
                onClick={() => {
                  handleTextColorChange(editor, color.textColor);
                  onSelect(color.textColor);
                }}
              />
            ))}
            <IconButton
              type="button"
              variant="secondary"
              size="sm"
              aria-label="Clear text color"
              onClick={() => {
                handleTextColorChange(editor, null);
                onSelect(null);
              }}
            >
              <Icon icon={DeactivatedOutline} />
            </IconButton>
          </div>
        </div>
      </div>
    </Collapsible>
  );
}
