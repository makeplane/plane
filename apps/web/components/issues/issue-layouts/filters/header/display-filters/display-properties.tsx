/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { Menu as BaseMenu } from "@base-ui/react/menu";
import { MenuGroup, MenuLabel } from "@makeplane/propel/components/menu";
import { Toggle, ToggleLabel } from "@makeplane/propel/elements/toggle";
// plane constants
import { ISSUE_DISPLAY_PROPERTIES } from "@plane/constants";
// plane i18n
import { useTranslation } from "@plane/i18n";
// types
import type { IIssueDisplayProperties } from "@plane/types";
// hooks
import { useProjectEstimates } from "@/hooks/store/estimates";

type Props = {
  displayProperties: IIssueDisplayProperties;
  displayPropertiesToRender: (keyof IIssueDisplayProperties)[];
  handleUpdate: (updatedDisplayProperties: Partial<IIssueDisplayProperties>) => void;
  cycleViewDisabled?: boolean;
  moduleViewDisabled?: boolean;
  isEpic?: boolean;
};

export const FilterDisplayProperties = observer(function FilterDisplayProperties(props: Props) {
  const {
    displayProperties,
    displayPropertiesToRender,
    handleUpdate,
    cycleViewDisabled = false,
    moduleViewDisabled = false,
    isEpic = false,
  } = props;
  // router
  const { projectId } = useParams();
  // hooks
  const { t } = useTranslation();
  const { areEstimateEnabledByProjectId } = useProjectEstimates();
  // Workspace-level views have no project in the route and mix projects, so estimates stay listed there.
  const estimateDisabled = !!projectId && !areEstimateEnabledByProjectId(projectId.toString());

  // Filter out "cycle", "module" and "estimate" keys when that feature is off for the project
  // Also filter out display properties that should not be rendered
  const filteredDisplayProperties = ISSUE_DISPLAY_PROPERTIES.filter((property) => {
    if (!displayPropertiesToRender.includes(property.key)) return false;
    switch (property.key) {
      case "cycle":
        return !cycleViewDisabled;
      case "modules":
        return !moduleViewDisabled;
      case "estimate":
        return !estimateDisabled;
      default:
        return true;
    }
  }).map((property) => {
    if (isEpic && property.key === "sub_issue_count") {
      return { ...property, titleTranslationKey: "issue.display.properties.work_item_count" };
    }
    return property;
  });

  return (
    <MenuGroup>
      <MenuLabel>{t("issue.display.properties.label")}</MenuLabel>
      {/* The toggle pills wrap, so this section fixes the menu's width instead of following it. */}
      <div className="flex w-72 flex-wrap items-center gap-2 px-2 pt-0.5 pb-1.5">
        {filteredDisplayProperties.map((displayProperty) => {
          const isSelected = !!displayProperties?.[displayProperty.key];

          return (
            <BaseMenu.CheckboxItem
              key={displayProperty.key}
              checked={isSelected}
              closeOnClick={false}
              onCheckedChange={(checked) => handleUpdate({ [displayProperty.key]: checked })}
              render={<Toggle size="sm" render={<div />} data-pressed={isSelected ? "" : undefined} />}
            >
              <ToggleLabel>{t(displayProperty.titleTranslationKey)}</ToggleLabel>
            </BaseMenu.CheckboxItem>
          );
        })}
      </div>
    </MenuGroup>
  );
});
