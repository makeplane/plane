/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React, { useState } from "react";
import { observer } from "mobx-react";
import { HelpOutline, PagesOutline, PlayCircleOutline } from "@makeplane/propel/icons";
import { WEB_BASE_PATH } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// ui
import { Icon } from "@makeplane/propel/components/icon";
import { Menu, MenuContent, MenuFooter, MenuItem, MenuSeparator, MenuTrigger } from "@makeplane/propel/components/menu";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { IconButton } from "@makeplane/propel/elements/icon-button";
// components
import { ProductUpdatesModal } from "@/components/global";
import { PlaneVersionNumber } from "@/components/global/version-number";
import { Tutorial, startTutorial } from "@/components/tienda-negocio/tutorial/tutorial";
// hooks
import { usePowerK } from "@/hooks/store/use-power-k";

export const HelpMenuRoot = observer(function HelpMenuRoot() {
  // store hooks
  const { t } = useTranslation();
  const { toggleShortcutsListModal } = usePowerK();
  // states
  const [isProductUpdatesModalOpen, setProductUpdatesModalOpen] = useState(false);

  return (
    <>
      <ProductUpdatesModal isOpen={isProductUpdatesModalOpen} handleClose={() => setProductUpdatesModalOpen(false)} />
      {/* el tutorial vive acá porque el botón de ayuda está en todas las pantallas del espacio de trabajo */}
      <Tutorial />

      <Menu>
        <Tooltip label={t("power_k.group_titles.help")} side="bottom">
          <MenuTrigger
            render={
              <IconButton
                variant="ghost"
                size="md"
                aria-label={t("power_k.group_titles.help")}
                render={
                  <button type="button" data-tour="ayuda" className="data-popup-open:bg-layer-transparent-active" />
                }
              >
                <HelpOutline className="size-4.5" />
              </IconButton>
            }
          />
        </Tooltip>
        <MenuContent
          side="bottom"
          align="end"
          footer={
            <MenuFooter>
              <PlaneVersionNumber />
            </MenuFooter>
          }
        >
          <MenuItem
            icon={<Icon icon={PlayCircleOutline} tint="secondary" />}
            label="Tutorial"
            onClick={() => startTutorial()}
          />
          {/* la guía de uso en pdf: se arma desde docs/guia-de-uso */}
          <MenuItem
            icon={<Icon icon={PagesOutline} tint="secondary" />}
            label={t("documentation")}
            onClick={() => window.open(`${WEB_BASE_PATH}/guia-de-uso.pdf`, "_blank", "noopener")}
          />
          <MenuSeparator />
          <MenuItem label={t("keyboard_shortcuts")} onClick={() => toggleShortcutsListModal(true)} />
          <MenuItem label={t("whats_new")} onClick={() => setProductUpdatesModalOpen(true)} />
        </MenuContent>
      </Menu>
    </>
  );
});
