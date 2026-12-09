/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
// ui
import { DialogActions, DialogInfo } from "@makeplane/propel/components/dialog";
// components
import { bridgeUrl } from "@/components/home/tienda-negocio/bridge";

// abajo de las novedades, el link a la ayuda del sistema de tickets
export function ProductUpdatesFooter() {
  const { t } = useTranslation();
  return (
    <DialogActions>
      <DialogInfo>
        <a
          href={bridgeUrl("/ayuda")}
          target="_blank"
          rel="noopener noreferrer"
          className="text-body-xs-regular text-secondary underline-offset-1 outline-none hover:text-primary hover:underline"
        >
          {t("home.tn.quick.help")}
        </a>
      </DialogInfo>
    </DialogActions>
  );
}
