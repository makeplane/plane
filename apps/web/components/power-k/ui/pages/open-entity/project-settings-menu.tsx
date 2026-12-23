/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { EUserPermissionsLevel, PROJECT_SETTINGS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import type { TPowerKContext } from "@/components/power-k/core/types";
import { PowerKSettingsMenu } from "@/components/power-k/menus/settings";
import { PROJECT_SETTINGS_ICONS } from "@/components/settings/project/sidebar/item-icon";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import { isProjectSettingOpen } from "@/helpers/settings-access";
import { useProjectCapabilities } from "@/hooks/use-effective-capabilities";

type Props = {
  context: TPowerKContext;
  handleSelect: (href: string) => void;
};

export const PowerKOpenProjectSettingsMenu = observer(function PowerKOpenProjectSettingsMenu(props: Props) {
  const { context, handleSelect } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { allowPermissions } = useUserPermissions();
  const { accessAnswer } = useProjectCapabilities(
    context.params.workspaceSlug?.toString(),
    context.params.projectId?.toString()
  );
  // derived values
  const settingsList = Object.values(PROJECT_SETTINGS).filter(
    (setting) =>
      context.params.workspaceSlug &&
      context.params.projectId &&
      isProjectSettingOpen(
        accessAnswer,
        setting.key,
        allowPermissions(
          setting.access,
          EUserPermissionsLevel.PROJECT,
          context.params.workspaceSlug?.toString(),
          context.params.projectId?.toString()
        )
      )
  );
  const settingsListWithIcons = settingsList.map((setting) =>
    Object.assign({}, setting, {
      label: t(setting.i18n_label),
      icon: PROJECT_SETTINGS_ICONS[setting.key],
    })
  );

  return <PowerKSettingsMenu settings={settingsListWithIcons} onSelect={(setting) => handleSelect(setting.href)} />;
});
