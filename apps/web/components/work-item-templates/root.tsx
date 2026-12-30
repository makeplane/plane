/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { Switch } from "@makeplane/propel/components/switch";
// plane imports
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TWorkItemTemplate } from "@plane/types";
// components
import { DataTable } from "@/components/common/data-table";
import { PageHead } from "@/components/core/page-title";
import { OptionSwitch } from "@/components/product-board/root";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useProject } from "@/hooks/store/use-project";
import { useUser } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { WorkItemTemplateService } from "@/services/work-item-template.service";
// local imports
import { getTemplateErrorKey, NEW_TEMPLATE_ID, templatesKey } from "./helper";

const service = new WorkItemTemplateService();
const SCOPES = ["all", "mine"] as const;

type Props = { workspaceSlug: string };

/** Templates of the workspace. Everyone here reads and creates; the author and admins change. */
export const WorkItemTemplatesRoot = observer(function WorkItemTemplatesRoot({ workspaceSlug }: Props) {
  const { t } = useTranslation();
  const router = useAppRouter();
  const { data: user } = useUser();
  const { getUserDetails } = useMember();
  const { getProjectById } = useProject();
  // states
  const [scope, setScope] = useState<(typeof SCOPES)[number]>("all");
  const [deleted, setDeleted] = useState<TWorkItemTemplate | undefined>(undefined);
  const [isDeleting, setIsDeleting] = useState(false);
  // data
  const { data, error, mutate } = useSWR(templatesKey(workspaceSlug), () => service.list(workspaceSlug));
  const templates = useMemo(
    () => (data ?? []).filter((template) => scope === "all" || template.created_by === user?.id),
    [data, scope, user?.id]
  );
  const base = `/${workspaceSlug}/work-item-templates`;

  const run = async (action: () => Promise<unknown>): Promise<boolean> => {
    try {
      await action();
      await mutate();
      return true;
    } catch (failure) {
      setToast({ type: "error", title: t("toast.error"), message: t(getTemplateErrorKey(failure)) });
      return false;
    }
  };

  const handleDelete = async () => {
    if (!deleted) return;
    setIsDeleting(true);
    const isDone = await run(() => service.remove(workspaceSlug, deleted.id));
    setIsDeleting(false);
    setDeleted(undefined);
    if (isDone) setToast({ type: "success", title: t("work_item_template.deleted") });
  };

  const columns = [
    {
      key: "name",
      content: t("work_item_template.name"),
      tdRender: (template: TWorkItemTemplate) => (
        <div className="flex max-w-md flex-col">
          <Link
            href={`${base}/${template.id}`}
            className="truncate text-body-xs-medium text-primary hover:underline"
            title={template.name}
          >
            {template.name}
          </Link>
          {template.description && (
            <span className="truncate text-caption-md-regular text-tertiary" title={template.description}>
              {template.description}
            </span>
          )}
        </div>
      ),
    },
    {
      key: "author",
      content: t("work_item_template.author"),
      tdRender: (template: TWorkItemTemplate) =>
        (template.created_by && getUserDetails(template.created_by)?.display_name) || "—",
    },
    {
      key: "steps",
      content: t("work_item_template.steps"),
      tdRender: (template: TWorkItemTemplate) => template.steps.length,
    },
    {
      key: "duration",
      content: t("work_item_template.duration"),
      tdRender: (template: TWorkItemTemplate) => t("work_item_template.workdays", { count: template.total_days }),
    },
    {
      key: "project",
      content: t("work_item_template.default_project"),
      tdRender: (template: TWorkItemTemplate) =>
        (template.default_project_id && getProjectById(template.default_project_id)?.name) || "—",
    },
    {
      key: "active",
      content: t("work_item_template.active"),
      tdRender: (template: TWorkItemTemplate) => (
        <Switch
          size="sm"
          checked={template.is_active}
          disabled={!template.can_edit}
          aria-label={`${t("work_item_template.active")}: ${template.name}`}
          onCheckedChange={(is_active) => void run(() => service.update(workspaceSlug, template.id, { is_active }))}
        />
      ),
    },
    {
      key: "actions",
      content: "",
      tdRender: (template: TWorkItemTemplate) =>
        template.can_edit && (
          <div className="flex items-center justify-end gap-1">
            <Button
              variant="ghost"
              size="sm"
              stretch="auto"
              label={t("edit")}
              onClick={() => router.push(`${base}/${template.id}`)}
            />
            <Button variant="ghost" size="sm" stretch="auto" label={t("delete")} onClick={() => setDeleted(template)} />
          </div>
        ),
    },
  ];

  return (
    <div className="flex w-full flex-col gap-4 px-page-x py-4">
      <PageHead title={t("work_item_template.title")} />
      <ConfirmDialog
        isOpen={!!deleted}
        isSubmitting={isDeleting}
        title={t("work_item_template.delete.title")}
        content={t("work_item_template.delete.description", { name: deleted?.name ?? "" })}
        handleClose={() => setDeleted(undefined)}
        handleSubmit={handleDelete}
      />
      <div className="flex flex-wrap items-center gap-3">
        <OptionSwitch
          label={t("work_item_template.show")}
          options={SCOPES}
          value={scope}
          getLabel={(option) => t(`work_item_template.${option}`)}
          onChange={setScope}
        />
        <p className="text-body-xs-regular text-tertiary">{t("work_item_template.description")}</p>
        <div className="ml-auto">
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            label={t("work_item_template.create")}
            onClick={() => router.push(`${base}/${NEW_TEMPLATE_ID}`)}
          />
        </div>
      </div>
      {error && !data ? (
        <p className="text-body-sm-regular text-tertiary">{t("something_went_wrong_please_try_again")}</p>
      ) : data && !templates.length ? (
        <div className="flex flex-col items-center gap-1 py-16 text-center">
          <p className="text-body-sm-medium text-primary">
            {t(data.length ? "work_item_template.empty_mine" : "work_item_template.empty")}
          </p>
          <p className="text-body-xs-regular text-tertiary">{t("work_item_template.empty_hint")}</p>
        </div>
      ) : (
        <DataTable columns={columns} data={templates} keyExtractor={(template) => template.id} isLoading={!data} />
      )}
    </div>
  );
});
