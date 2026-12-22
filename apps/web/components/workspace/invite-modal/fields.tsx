/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import type { Control, FieldArrayWithId, FormState } from "react-hook-form";
import { Controller } from "react-hook-form";
// plane imports
import { Field } from "@makeplane/propel/components/field";
import { Input, InputGroup } from "@makeplane/propel/components/input";
import { useTranslation } from "@plane/i18n";
import { PROJECT_ROLE } from "@plane/constants";
import { CloseOutline } from "@makeplane/propel/icons";
import { Select } from "@plane/blocks/select";
import { cn } from "@plane/utils";
// components
import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
import { PROJECT_MANAGER_ROLE_FLAG_CODE } from "@/components/project/project-manager-access.helpers";
import { workspaceRoleChoices } from "@/components/workspace/role-choice";
import { useWorkspaceRoles } from "@/components/teams/use-workspace-roles";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import type { InvitationFormValues } from "@/hooks/use-workspace-invitation";

type TRoleOption = { key: number; label: string };
/** The job role choices: "" stands for no role, otherwise the id of a workspace role. */
type TJobRoleOption = { key: string; label: string };

type TInvitationFieldsProps = {
  workspaceSlug: string;
  fields: FieldArrayWithId<InvitationFormValues, "emails", "id">[];
  control: Control<InvitationFormValues>;
  formState: FormState<InvitationFormValues>;
  remove: (index: number) => void;
  className?: string;
};

export const InvitationFields = observer(function InvitationFields(props: TInvitationFieldsProps) {
  const {
    workspaceSlug,
    fields,
    control,
    formState: { errors },
    remove,
    className,
  } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { workspaceInfoBySlug } = useUserPermissions();
  // derived values
  const currentWorkspaceRole = workspaceInfoBySlug(workspaceSlug.toString())?.role;
  const { allowed: isManagerEnabled } = useWorkspaceFeatureAccess(
    workspaceSlug.toString(),
    PROJECT_MANAGER_ROLE_FLAG_CODE
  );
  // A member can only invite at or below their own role.
  const roleOptions: TRoleOption[] = workspaceRoleChoices(currentWorkspaceRole, isManagerEnabled === true);
  // the job role is optional, so the list starts with "no role"
  const { roles: workspaceRoles } = useWorkspaceRoles(workspaceSlug);
  const jobRoleOptions: TJobRoleOption[] = [
    { key: "", label: t("team_hub.no_role") },
    ...workspaceRoles.map((role) => ({ key: role.id, label: role.title })),
  ];

  return (
    <div className={cn("mb-3 space-y-4", className)}>
      {fields.map((field, index) => (
        <div
          key={field.id}
          className="group relative mb-1 flex w-full items-start justify-between gap-x-4 text-body-xs-regular"
        >
          <div className="w-full">
            <Controller
              control={control}
              name={`emails.${index}.email`}
              rules={{
                required: t("workspace_settings.settings.members.modal.errors.required"),
                pattern: {
                  value: /^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$/i,
                  message: t("workspace_settings.settings.members.modal.errors.invalid"),
                },
              }}
              render={({ field: { value, onChange, ref } }) => (
                <>
                  <Field name="input" invalid={Boolean(errors.emails?.[index]?.email)}>
                    <InputGroup size="2xl">
                      <Input
                        size="2xl"
                        id={`emails.${index}.email`}
                        name={`emails.${index}.email`}
                        type="text"
                        value={value}
                        onChange={onChange}
                        ref={ref}
                        placeholder={t("workspace_settings.settings.members.modal.placeholder")}
                      />
                    </InputGroup>
                  </Field>
                  {errors.emails?.[index]?.email && (
                    <span className="ml-1 text-caption-sm-regular text-danger-primary">
                      {errors.emails?.[index]?.email?.message}
                    </span>
                  )}
                </>
              )}
            />
          </div>
          <div className="flex shrink-0 items-center justify-between gap-2">
            <div className="flex flex-col gap-1">
              <Controller
                control={control}
                name={`emails.${index}.workspace_role`}
                render={({ field: { value, onChange } }) => {
                  const selected = jobRoleOptions.find((option) => option.key === (value ?? ""));
                  return (
                    <div className="w-32 grow">
                      <Select<TJobRoleOption>
                        value={selected ?? null}
                        onChange={(val) => onChange(val ? String(val) : null)}
                        getValues={() => jobRoleOptions}
                        getOptionValue={(option) => option.key}
                        getOptionLabel={(option) => option.label}
                        showSearch={false}
                        pinSelected={false}
                      >
                        <Select.Trigger<TJobRoleOption> variant="select-2xl">
                          <span className="min-w-0 flex-1 truncate text-left text-caption-sm-regular sm:text-body-xs-regular">
                            {selected?.label ?? t("team_hub.no_role")}
                          </span>
                        </Select.Trigger>
                      </Select>
                    </div>
                  );
                }}
              />
            </div>
            <div className="flex flex-col gap-1">
              <Controller
                control={control}
                name={`emails.${index}.role`}
                rules={{ required: true }}
                render={({ field: { value, onChange } }) => (
                  <div className="w-24 grow">
                    <Select<TRoleOption>
                      value={roleOptions.find((role) => role.key === value) ?? null}
                      onChange={(val) => onChange(Number(val))}
                      getValues={() => roleOptions}
                      getOptionValue={(role) => String(role.key)}
                      getOptionLabel={(role) => role.label}
                      showSearch={false}
                      pinSelected={false}
                    >
                      <Select.Trigger<TRoleOption> variant="select-2xl">
                        <span className="min-w-0 flex-1 truncate text-left text-caption-sm-regular sm:text-body-xs-regular">
                          {PROJECT_ROLE[value]}
                        </span>
                      </Select.Trigger>
                    </Select>
                  </div>
                )}
              />
            </div>
            {fields.length > 1 && (
              <div className="flex-item flex w-6">
                <button
                  type="button"
                  className="place-items-center self-center rounded-sm"
                  onClick={() => remove(index)}
                >
                  <CloseOutline className="h-4 w-4 text-secondary" />
                </button>
              </div>
            )}
          </div>
        </div>
      ))}
    </div>
  );
});
