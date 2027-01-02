/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Icon as PropelIcon } from "@makeplane/propel/components/icon";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
import { Button as ButtonChrome } from "@makeplane/propel/elements/button";
import { ChevronDownOutline } from "@makeplane/propel/icons";
import { ISSUE_LAYOUTS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { EIssueLayoutTypes } from "@plane/types";
import { IssueLayoutIcon } from "../../layout-icon";

export function MobileLayoutSelection({
  layouts,
  onChange,
  activeLayout,
}: {
  layouts: EIssueLayoutTypes[];
  onChange: (layout: EIssueLayoutTypes) => void;
  activeLayout?: EIssueLayoutTypes;
  isMobile?: boolean;
}) {
  const { t } = useTranslation();
  const allowedLayouts = new Set(layouts);
  return (
    // Propel's `Menu` renders no element of its own; this host keeps the legacy menu root's grow-and-center slot.
    <div className="flex flex-grow justify-center text-body-xs-regular text-secondary">
      <Menu>
        {/* The trigger fills the grown cell (legacy `customButtonClassName`) so the whole cell opens the menu. */}
        <MenuTrigger
          aria-label={t("common.layout")}
          render={
            <button type="button" className="flex flex-grow justify-center text-body-xs-regular text-secondary" />
          }
        >
          {/* `MenuTrigger` supplies the real button, so this is chrome only. */}
          <ButtonChrome variant="secondary" size="md" stretch="auto" render={<span />}>
            {activeLayout && <IssueLayoutIcon layout={activeLayout} size={16} className="size-4" />}
            <ChevronDownOutline className="my-auto size-4 text-secondary" />
          </ButtonChrome>
        </MenuTrigger>
        <MenuContent side="bottom" align="start">
          {ISSUE_LAYOUTS.filter((l) => allowedLayouts.has(l.key)).map((layout) => (
            <MenuItem
              key={layout.key}
              icon={<PropelIcon icon={<IssueLayoutIcon layout={layout.key} className="h-3 w-3" />} />}
              label={t(layout.i18n_label)}
              onClick={() => {
                if (layout.key !== activeLayout) onChange(layout.key);
              }}
            />
          ))}
        </MenuContent>
      </Menu>
    </div>
  );
}
