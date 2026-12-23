/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { useForm, Controller, useFieldArray } from "react-hook-form";
// plane imports
import { PROJECT_ROLE, EUserPermissions } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Button } from "@makeplane/propel/components/button";
import { AddOutline, ChevronDownOutline, CloseOutline } from "@makeplane/propel/icons";
import { setToast } from "@plane/blocks/toast";
import { Select } from "@plane/blocks/select";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
// components
import { MemberSelect } from "@/components/dropdowns/member/member-select";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUserPermissions } from "@/hooks/store/user";
import { useProjectCapabilities } from "@/hooks/use-effective-capabilities";
import { useProjectManagerAccess } from "@/components/project/use-project-manager-access";
import { toRoleChoice } from "@/components/workspace/role-choice";
// helpers
import { isAssignableProjectRole, maxAssignableProjectRole } from "@/helpers/capability-rules";
// local imports
import { isRateRefusal, withRateAnswers, type TRateAnswers, type TRateRefusal } from "./rate-required/helper";
import { RateRequiredList } from "./rate-required/list";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: () => void;
  projectId: string;
  workspaceSlug: string;
};

type member = {
  role: EUserPermissions;
  member_id: string;
};

type FormValues = {
  members: member[];
};

type TRoleOption = {
  key: EUserPermissions;
  label: string;
};

const defaultValues: FormValues = {
  members: [
    {
      role: 5,
      member_id: "",
    },
  ],
};

export const SendProjectInvitationModal = observer(function SendProjectInvitationModal(props: Props) {
  const { isOpen, onClose, onSuccess, projectId, workspaceSlug } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { getProjectRoleByWorkspaceSlugAndProjectId } = useUserPermissions();
  const {
    project: { getProjectMemberDetails, bulkAddMembersToProject },
    workspace: { workspaceMemberIds, getWorkspaceMemberDetails },
  } = useMember();
  // form info
  const {
    formState: { errors, isSubmitting },
    watch,
    setValue,
    reset,
    handleSubmit,
    control,
  } = useForm<FormValues>();
  const { fields, append, remove } = useFieldArray({
    control,
    name: "members",
  });
  // the server's refusal while some of the picked people have no rate in the project's currency
  const [refusal, setRefusal] = useState<TRateRefusal | null>(null);
  const [answers, setAnswers] = useState<TRateAnswers>({});
  const forgetRates = () => {
    setRefusal(null);
    setAnswers({});
  };
  // derived values
  const { isRoleEnabled } = useProjectManagerAccess(workspaceSlug, projectId);
  const currentProjectRole = getProjectRoleByWorkspaceSlugAndProjectId(workspaceSlug, projectId);
  const { accessAnswer } = useProjectCapabilities(workspaceSlug, projectId);
  // someone managing members without being admin hands out only roles below their own
  const isBelowOwnOnly = !!accessAnswer?.enabled && Number(currentProjectRole) !== EUserPermissions.ADMIN;
  const canGive = (role: number) =>
    isBelowOwnOnly
      ? isAssignableProjectRole(role, Number(currentProjectRole), isRoleEnabled)
      : role <= Number(currentProjectRole ?? EUserPermissions.GUEST);
  const uninvitedPeople =
    workspaceMemberIds?.filter((userId) => {
      const workspaceMember = getWorkspaceMemberDetails(userId);
      if (!workspaceMember?.member) return false;
      // a workspace admin takes no role lower than admin, so only a project admin can add one
      if (isBelowOwnOnly && Number(workspaceMember.role) === EUserPermissions.ADMIN) return false;
      const projectMemberDetails = getProjectMemberDetails(userId, projectId);
      const isInvited = projectMemberDetails?.member.id && projectMemberDetails?.original_role;
      return !isInvited;
    }) ?? [];

  const onSubmit = async (formData: FormValues) => {
    if (!workspaceSlug || !projectId || isSubmitting) return;

    const payload = { members: withRateAnswers(formData.members, answers) };

    await bulkAddMembersToProject(workspaceSlug.toString(), projectId.toString(), payload)
      .then(() => {
        if (onSuccess) onSuccess();
        onClose();
        setToast({
          title: "Success!",
          type: "success",
          message: "Members added successfully.",
        });
        forgetRates();
        reset(defaultValues);
        return;
      })
      .catch((error) => {
        // the picked people stay, so their rates can be given right here
        if (isRateRefusal(error)) return setRefusal(error);
        console.error(error);
        if (typeof error?.error === "string") setToast({ title: t("error"), type: "error", message: error.error });
        forgetRates();
        reset(defaultValues);
        return;
      });
  };

  const handleClose = () => {
    onClose();
    forgetRates();

    const timeout = setTimeout(() => {
      reset(defaultValues);
      clearTimeout(timeout);
    }, 500);
  };

  const appendField = () => {
    append({
      role: 5,
      member_id: "",
    });
  };

  useEffect(() => {
    if (fields.length === 0) {
      append([
        {
          role: 5,
          member_id: "",
        },
      ]);
    }
  }, [fields, append]);

  const checkCurrentOptionWorkspaceRole = (value: string) => {
    const currentMemberWorkspaceRole = getWorkspaceMemberDetails(value)?.role;
    if (!value || !currentMemberWorkspaceRole) return PROJECT_ROLE;

    const isGuestOROwner = [EUserPermissions.ADMIN, EUserPermissions.GUEST].includes(
      currentMemberWorkspaceRole as EUserPermissions
    );

    return Object.fromEntries(
      Object.entries(PROJECT_ROLE).filter(
        ([key]) => !isGuestOROwner || [currentMemberWorkspaceRole].includes(parseInt(key))
      )
    );
  };

  const getRoleOptions = (memberId: string): TRoleOption[] =>
    Object.entries(checkCurrentOptionWorkspaceRole(memberId))
      .filter(([key]) => canGive(parseInt(key)))
      .filter(([key]) => isRoleEnabled || parseInt(key) !== EUserPermissions.MANAGER)
      .map(([key, label]) => ({ key: parseInt(key) as EUserPermissions, label }));

  const handleMemberChange = (index: number, memberId: string, onChange: (val: string) => void) => {
    onChange(memberId);
    // Update the role to the workspace role, or Manager for a default manager, when member ID changes
    const workspaceMemberDetails = getWorkspaceMemberDetails(memberId);
    const choice = toRoleChoice(workspaceMemberDetails ?? { role: EUserPermissions.GUEST }, isRoleEnabled);
    const ceiling = maxAssignableProjectRole(Number(currentProjectRole), isRoleEnabled) ?? EUserPermissions.GUEST;
    setValue(`members.${index}.role`, isBelowOwnOnly && !canGive(choice) ? ceiling : choice);
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) handleClose();
      }}
    >
      <DialogContent size="md">
        <form onSubmit={handleSubmit(onSubmit)} className="flex min-h-0 flex-1 flex-col">
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>{t("project_settings.members.invite_members.title")}</DialogTitle>
                <DialogDescription>{t("project_settings.members.invite_members.sub_heading")}</DialogDescription>
              </DialogHeading>
            </DialogHeader>
            <DialogBody>
              <div className="space-y-4">
                {fields.map((field, index) => (
                  <div
                    key={field.id}
                    className="group mb-1 flex w-full items-start justify-between gap-x-4 text-body-xs-regular"
                  >
                    <div className="flex w-full grow flex-col gap-1">
                      <Controller
                        control={control}
                        name={`members.${index}.member_id`}
                        rules={{ required: "Please select a member" }}
                        render={({ field: { value, onChange } }) => (
                          <MemberSelect
                            value={value || null}
                            onChange={(val: string) => handleMemberChange(index, val, onChange)}
                            variant="select-lg"
                            memberIds={uninvitedPeople}
                            placeholder="Select co-worker"
                          />
                        )}
                      />
                      {errors.members && errors.members[index]?.member_id && (
                        <span className="px-1 text-body-xs-regular text-danger-primary">
                          {errors.members[index]?.member_id?.message}
                        </span>
                      )}
                    </div>

                    <div className="flex shrink-0 items-center justify-between gap-2">
                      <div className="flex flex-col gap-1">
                        <Controller
                          name={`members.${index}.role`}
                          control={control}
                          rules={{ required: "Select Role" }}
                          render={({ field: { value, onChange } }) => {
                            const roleOptions = getRoleOptions(watch(`members.${index}.member_id`));
                            return (
                              <div className="w-32">
                                <Select<TRoleOption>
                                  getValues={() => roleOptions}
                                  value={roleOptions.find((role) => role.key === value) ?? null}
                                  onChange={(key) => onChange(parseInt(key))}
                                  getOptionValue={(role) => String(role.key)}
                                  getOptionLabel={(role) => role.label}
                                  placeholder="Select role"
                                  showSearch={false}
                                  pinSelected={false}
                                >
                                  <Select.Trigger<TRoleOption>
                                    variant="pill-md"
                                    appendIcon={<ChevronDownOutline />}
                                    tooltip={{ emptyContent: "Select role" }}
                                  >
                                    <span className="min-w-0 grow truncate text-left capitalize">
                                      {value ? PROJECT_ROLE[value] : "Select role"}
                                    </span>
                                  </Select.Trigger>
                                </Select>
                              </div>
                            );
                          }}
                        />
                        {errors.members && errors.members[index]?.role && (
                          <span className="px-1 text-body-xs-regular text-danger-primary">
                            {errors.members[index]?.role?.message}
                          </span>
                        )}
                      </div>

                      {fields.length > 1 && (
                        <div className="flex-item flex w-6">
                          <button
                            type="button"
                            aria-label={t("remove")}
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
                {refusal && (
                  <RateRequiredList
                    refusal={refusal}
                    memberIds={refusal.member_ids.filter((memberId) =>
                      watch("members").some((member) => member.member_id === memberId)
                    )}
                    answers={answers}
                    onChange={setAnswers}
                    nameOf={(memberId) => getWorkspaceMemberDetails(memberId)?.member.display_name ?? memberId}
                  />
                )}
              </div>
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <div className="flex w-full items-center justify-between gap-2">
              <button
                type="button"
                className="flex items-center gap-2 bg-transparent py-2 pr-3 text-body-xs-medium text-accent-primary outline-accent-strong"
                onClick={appendField}
              >
                <AddOutline className="h-4 w-4" />
                {t("common.add_more")}
              </button>
              <div className="flex items-center gap-2">
                <Button variant="secondary" size="md" stretch="auto" label={t("cancel")} onClick={handleClose} />
                <Button
                  variant="primary"
                  size="md"
                  stretch="auto"
                  type="submit"
                  label={
                    isSubmitting
                      ? `${fields && fields.length > 1 ? `${t("add_members")}...` : `${t("add_member")}...`}`
                      : `${fields && fields.length > 1 ? t("add_members") : t("add_member")}`
                  }
                  loading={isSubmitting}
                />
              </div>
            </div>
          </DialogActions>
        </form>
      </DialogContent>
    </Dialog>
  );
});
