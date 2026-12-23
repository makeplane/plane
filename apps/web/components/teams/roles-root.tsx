/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { FormEvent } from "react";
import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
// ui
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import { TextArea } from "@makeplane/propel/components/text-area";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import { useEffectiveCapabilities } from "@/hooks/use-effective-capabilities";
// services
import { teamService, type TWorkspaceRole } from "@/services/team.service";
// local imports
import { describeTeamsError } from "./team-errors";

type Props = { workspaceSlug: string };

/** Roles of the workspace: a title and a description. Admins define them; members can read them. */
export const TeamRolesRoot = observer(function TeamRolesRoot({ workspaceSlug }: Props) {
  // hooks
  const { allowPermissions } = useUserPermissions();
  const { t } = useTranslation();
  // the words of the Teams errors, in the language of the page
  const errorCopy = { planRestricted: t("team_hub.plan_restricted"), generic: t("team_hub.generic_error") };
  const { hasCapability } = useEffectiveCapabilities(workspaceSlug);
  const canManage = hasCapability(
    "team.manage",
    allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE)
  );
  const {
    data: roles,
    error,
    isLoading,
    mutate,
  } = useSWR<TWorkspaceRole[]>(workspaceSlug ? ["workspaceRoles", workspaceSlug] : null, () =>
    teamService.listRoles(workspaceSlug)
  );
  // form state
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [isSaving, setIsSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  // edit state
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editDescription, setEditDescription] = useState("");

  const planError = error ? describeTeamsError(error, errorCopy) : null;

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    if (!title.trim()) return;
    setIsSaving(true);
    setFormError(null);
    try {
      await teamService.createRole(workspaceSlug, { title: title.trim(), description: description.trim() });
      setTitle("");
      setDescription("");
      await mutate();
      setToast({ type: "success", title: t("team_hub.role_added") });
    } catch (err) {
      setFormError(describeTeamsError(err, errorCopy).message);
    } finally {
      setIsSaving(false);
    }
  };

  const startEdit = (role: TWorkspaceRole) => {
    setEditingId(role.id);
    setEditTitle(role.title);
    setEditDescription(role.description);
    setFormError(null);
  };

  const handleSaveEdit = async (roleId: string) => {
    if (!editTitle.trim()) return;
    setFormError(null);
    try {
      await teamService.updateRole(workspaceSlug, roleId, {
        title: editTitle.trim(),
        description: editDescription.trim(),
      });
      setEditingId(null);
      await mutate();
    } catch (err) {
      setFormError(describeTeamsError(err, errorCopy).message);
    }
  };

  const handleDelete = async (roleId: string) => {
    setFormError(null);
    try {
      await teamService.deleteRole(workspaceSlug, roleId);
      await mutate();
    } catch (err) {
      setFormError(describeTeamsError(err, errorCopy).message);
    }
  };

  if (planError?.isPlanRestricted) {
    return <p className="p-6 text-body-sm-regular text-secondary">{planError.message}</p>;
  }

  return (
    <div className="flex w-full max-w-3xl flex-col gap-6 p-6">
      {canManage && (
        <form onSubmit={handleCreate} className="flex flex-col gap-3 rounded-md border border-subtle p-4">
          <h3 className="text-body-sm-semibold text-primary">{t("team_hub.new_role")}</h3>
          <Input
            size="md"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder={t("team_hub.role_title")}
            maxLength={255}
            required
          />
          <TextArea
            size="md"
            surface="field"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder={t("team_hub.role_description")}
            rows={3}
          />
          <div className="flex justify-end">
            <Button
              type="submit"
              variant="primary"
              size="sm"
              stretch="auto"
              label={t("team_hub.add_role")}
              disabled={isSaving || !title.trim()}
            />
          </div>
        </form>
      )}

      {formError && <p className="text-body-xs-regular text-danger-primary">{formError}</p>}

      {isLoading && <p className="text-body-sm-regular text-tertiary">{t("team_hub.loading_roles")}</p>}

      {roles && roles.length === 0 && <p className="text-body-sm-regular text-tertiary">{t("team_hub.no_roles")}</p>}

      <ul className="flex flex-col gap-2">
        {(roles ?? []).map((role) => (
          <li key={role.id} className="flex flex-col gap-2 rounded-md border border-subtle p-4">
            {editingId === role.id ? (
              <>
                <Input
                  size="md"
                  value={editTitle}
                  onChange={(event) => setEditTitle(event.target.value)}
                  maxLength={255}
                />
                <TextArea
                  size="md"
                  surface="field"
                  value={editDescription}
                  onChange={(event) => setEditDescription(event.target.value)}
                  rows={3}
                />
                <div className="flex justify-end gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    stretch="auto"
                    label={t("team_hub.cancel")}
                    onClick={() => setEditingId(null)}
                  />
                  <Button
                    variant="primary"
                    size="sm"
                    stretch="auto"
                    label={t("team_hub.save")}
                    onClick={() => handleSaveEdit(role.id)}
                  />
                </div>
              </>
            ) : (
              <div className="flex items-start justify-between gap-3">
                <div className="flex flex-col gap-1">
                  <span className="text-body-sm-semibold text-primary">{role.title}</span>
                  {role.description && <span className="text-body-xs-regular text-secondary">{role.description}</span>}
                </div>
                {canManage && (
                  <div className="flex shrink-0 gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      stretch="auto"
                      label={t("team_hub.edit")}
                      onClick={() => startEdit(role)}
                    />
                    <Button
                      variant="secondary"
                      size="sm"
                      stretch="auto"
                      label={t("team_hub.delete")}
                      onClick={() => handleDelete(role.id)}
                    />
                  </div>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
});
