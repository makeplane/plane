/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { MoreHorizontalOutline } from "@makeplane/propel/icons";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { IconButton } from "@makeplane/propel/components/icon-button";
import type { IconButtonSize } from "@makeplane/propel/components/icon-button";
import { Icon } from "@makeplane/propel/components/icon";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
import { setToast } from "@plane/blocks/toast";
import type { TContextMenuItem } from "@plane/blocks/context-menu";
import { ContextMenu, getRenderableItems, resolveItemVariant } from "@plane/blocks/context-menu";
import { copyUrlToClipboard } from "@plane/utils";
// components
import { useModuleMenuItems } from "@/components/common/quick-actions-helper";
import { ArchiveModuleModal, CreateUpdateModuleModal, DeleteModuleModal } from "@/components/modules";
// hooks
import { useModule } from "@/hooks/store/use-module";
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";

type Props = {
  parentRef: React.RefObject<HTMLDivElement | null>;
  moduleId: string;
  projectId: string;
  workspaceSlug: string;
  customClassName?: string;
  size?: IconButtonSize;
};

export const ModuleQuickActions = observer(function ModuleQuickActions(props: Props) {
  const { parentRef, moduleId, projectId, workspaceSlug, customClassName, size = "md" } = props;
  // router
  const router = useAppRouter();
  // plane hooks
  const { t } = useTranslation();
  // states
  const [editModal, setEditModal] = useState(false);
  const [archiveModuleModal, setArchiveModuleModal] = useState(false);
  const [deleteModal, setDeleteModal] = useState(false);
  // store hooks
  const { allowPermissions } = useUserPermissions();

  const { getModuleById, restoreModule } = useModule();

  // derived values
  const moduleDetails = getModuleById(moduleId);
  // auth
  const isEditingAllowed = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug,
    projectId
  );

  const moduleLink = `${workspaceSlug}/projects/${projectId}/modules/${moduleId}`;
  const handleCopyText = () =>
    copyUrlToClipboard(moduleLink).then(() => {
      setToast({
        type: "success",
        title: "Enlace copiado",
        message: "Enlace del módulo copiado al portapapeles.",
      });
    });
  const handleOpenInNewTab = () => window.open(`/${moduleLink}`, "_blank");

  const handleRestoreModule = async () => {
    try {
      await restoreModule(workspaceSlug, projectId, moduleId);
      setToast({
        type: "success",
        title: "Restaurado",
        message: "Podés encontrar el módulo en los módulos del proyecto.",
      });
      router.push(`/${workspaceSlug}/projects/${projectId}/archives/modules`);
    } catch (_error) {
      setToast({
        type: "error",
        title: "Error",
        message: "No se pudo restaurar el módulo. Probá de nuevo.",
      });
    }
  };

  // Use unified menu hook from plane-web (resolves to CE or EE)
  const menuResult = useModuleMenuItems({
    moduleDetails: moduleDetails ?? undefined,
    workspaceSlug,
    projectId,
    moduleId,
    isEditingAllowed,
    handleEdit: () => setEditModal(true),
    handleArchive: () => setArchiveModuleModal(true),
    handleRestore: handleRestoreModule,
    handleDelete: () => setDeleteModal(true),
    handleCopyLink: handleCopyText,
    handleOpenInNewTab,
  });

  // Handle both CE (array) and EE (object) return types
  const MENU_ITEMS: TContextMenuItem[] = Array.isArray(menuResult) ? menuResult : menuResult.items;
  const additionalModals = Array.isArray(menuResult) ? null : menuResult.modals;

  const CONTEXT_MENU_ITEMS = MENU_ITEMS.map(function CONTEXT_MENU_ITEMS(item) {
    return {
      ...item,

      onClick: () => {
        item.action();
      },
    };
  });

  return (
    <>
      {moduleDetails && (
        <div className="fixed">
          <CreateUpdateModuleModal
            isOpen={editModal}
            onClose={() => setEditModal(false)}
            data={moduleDetails}
            projectId={projectId}
            workspaceSlug={workspaceSlug}
          />
          <ArchiveModuleModal
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            moduleId={moduleId}
            isOpen={archiveModuleModal}
            handleClose={() => setArchiveModuleModal(false)}
          />
          <DeleteModuleModal data={moduleDetails} isOpen={deleteModal} onClose={() => setDeleteModal(false)} />
          {additionalModals}
        </div>
      )}
      <ContextMenu parentRef={parentRef} items={CONTEXT_MENU_ITEMS} />
      {/* The legacy menu applied `customClassName` to the button around the trigger; a wrapper keeps
          that chrome off the Propel IconButton. */}
      <span className={customClassName}>
        <Menu>
          <MenuTrigger
            render={
              <IconButton
                variant="ghost"
                size={size}
                icon={<Icon icon={MoreHorizontalOutline} />}
                aria-label={t("aria_labels.projects_sidebar.toggle_quick_actions_menu")}
              />
            }
          />
          <MenuContent side="bottom" align="end">
            {getRenderableItems(MENU_ITEMS).map((item) => (
              <MenuItem
                key={item.key}
                variant={resolveItemVariant(item)}
                label={item.title ?? ""}
                description={item.description}
                icon={item.icon && <Icon icon={item.icon} />}
                disabled={item.disabled}
                onClick={() => {
                  item.action();
                }}
              />
            ))}
          </MenuContent>
        </Menu>
      </span>
    </>
  );
});
