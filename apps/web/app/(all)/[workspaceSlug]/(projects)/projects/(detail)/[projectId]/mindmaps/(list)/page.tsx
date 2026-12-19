/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
// icons
import { AddOutline, DeleteOutline, EditOutline } from "@makeplane/propel/icons";
// ui
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Input } from "@makeplane/propel/components/input";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TMindmapListItem } from "@plane/types";
// components
import { FEATURE_NOT_IN_PLAN_CODE } from "@/components/teams/team-errors";
import { PageHead } from "@/components/core/page-title";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { MindmapService } from "@/services/mindmap.service";
import type { Route } from "./+types/page";

const mindmapService = new MindmapService();

function ProjectMindmapsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  // states
  const [isCreating, setIsCreating] = useState(false);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<TMindmapListItem | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  // router
  const router = useAppRouter();
  // i18n
  const { t } = useTranslation();
  // store hooks
  const { getProjectById } = useProject();
  const { allowPermissions } = useUserPermissions();
  // fetching
  const {
    data: mindmaps,
    error,
    mutate,
  } = useSWR<TMindmapListItem[]>(["mindmaps", workspaceSlug, projectId], () =>
    mindmapService.list(workspaceSlug, projectId)
  );
  // derived values
  const project = getProjectById(projectId);
  const pageTitle = project?.name ? `${project.name} - ${t("mindmap.title")}` : undefined;
  const canWrite = allowPermissions([EUserPermissions.ADMIN, EUserPermissions.MEMBER], EUserPermissionsLevel.PROJECT);
  const isNotInPlan = (error as { code?: string } | undefined)?.code === FEATURE_NOT_IN_PLAN_CODE;
  const isTurnedOff = project?.mindmap_view === false;
  const mapUrl = (mindmapId: string) => `/${workspaceSlug}/projects/${projectId}/mindmaps/${mindmapId}`;

  const showError = (err: unknown) => {
    const apiMessage = (err as { error?: unknown } | undefined)?.error;
    const isPlanError = (err as { code?: unknown } | undefined)?.code === FEATURE_NOT_IN_PLAN_CODE;
    setToast({
      type: "error",
      title: t("common.toast.error"),
      message: isPlanError
        ? t("mindmap.not_in_plan")
        : typeof apiMessage === "string" && apiMessage.length > 0
          ? apiMessage
          : t("common.something_went_wrong_please_try_again"),
    });
  };

  const handleCreate = () => {
    if (isCreating) return;
    setIsCreating(true);
    mindmapService
      .create(workspaceSlug, projectId, t("mindmap.default_name"))
      .then((created) => router.push(mapUrl(created.id)))
      .catch(showError)
      .finally(() => setIsCreating(false));
  };

  const startRename = (mindmap: TMindmapListItem) => {
    setRenamingId(mindmap.id);
    setRenameValue(mindmap.name);
  };

  const commitRename = (mindmap: TMindmapListItem) => {
    const name = renameValue.trim();
    setRenamingId(null);
    if (!name || name === mindmap.name) return;
    mindmapService
      .rename(workspaceSlug, projectId, mindmap.id, name)
      .then(() => mutate())
      .catch(showError);
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setIsDeleting(true);
    try {
      await mindmapService.remove(workspaceSlug, projectId, deleteTarget.id);
      await mutate();
    } catch (err) {
      showError(err);
    } finally {
      setIsDeleting(false);
      setDeleteTarget(null);
    }
  };

  const renderContent = () => {
    if (isTurnedOff) return <p className="p-6 text-13 text-tertiary">{t("mindmap.disabled")}</p>;
    if (isNotInPlan) return <p className="p-6 text-13 text-tertiary">{t("mindmap.not_in_plan")}</p>;
    if (error) return <p className="p-6 text-13 text-tertiary">{t("common.something_went_wrong_please_try_again")}</p>;
    if (!mindmaps) return null;
    if (mindmaps.length === 0) return <p className="p-6 text-13 text-tertiary">{t("mindmap.empty")}</p>;

    return (
      <ul className="flex flex-col">
        {mindmaps.map((mindmap) => (
          <li key={mindmap.id} className="flex items-center gap-2 border-b border-subtle px-4 py-3">
            {renamingId === mindmap.id ? (
              <div className="flex-1">
                <Input
                  ref={(el) => el?.focus()}
                  size="md"
                  aria-label={t("mindmap.rename")}
                  value={renameValue}
                  onChange={(e) => setRenameValue(e.target.value)}
                  onBlur={() => commitRename(mindmap)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") commitRename(mindmap);
                    if (e.key === "Escape") {
                      setRenameValue(mindmap.name);
                      setRenamingId(null);
                    }
                  }}
                />
              </div>
            ) : (
              <Link href={mapUrl(mindmap.id)} className="flex-1 truncate text-body-sm-medium text-primary">
                {mindmap.name}
              </Link>
            )}
            {canWrite && renamingId !== mindmap.id && (
              <>
                <IconButton
                  variant="ghost"
                  size="md"
                  icon={<Icon icon={EditOutline} />}
                  aria-label={t("mindmap.rename")}
                  onClick={() => startRename(mindmap)}
                />
                <IconButton
                  variant="ghost"
                  size="md"
                  icon={<Icon icon={DeleteOutline} />}
                  aria-label={t("mindmap.delete")}
                  onClick={() => setDeleteTarget(mindmap)}
                />
              </>
            )}
          </li>
        ))}
      </ul>
    );
  };

  return (
    <>
      <PageHead title={pageTitle} />
      <div className="flex h-full w-full flex-col">
        {canWrite && !isNotInPlan && !isTurnedOff && (
          <div className="flex justify-end px-4 py-3">
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              label={t("mindmap.new")}
              icon={<Icon icon={AddOutline} />}
              onClick={handleCreate}
              loading={isCreating}
            />
          </div>
        )}
        {renderContent()}
      </div>
      <ConfirmDialog
        isOpen={!!deleteTarget}
        handleClose={() => setDeleteTarget(null)}
        handleSubmit={handleDelete}
        isSubmitting={isDeleting}
        title={t("mindmap.delete")}
        content={deleteTarget ? <span className="break-all">{deleteTarget.name}</span> : null}
      />
    </>
  );
}

export default observer(ProjectMindmapsPage);
