/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React, { useEffect, useState } from "react";
import { observer } from "mobx-react";
import type {
  Control,
  FieldArrayWithId,
  UseFieldArrayRemove,
  UseFormGetValues,
  UseFormSetValue,
  UseFormWatch,
} from "react-hook-form";
import { Controller, useFieldArray, useForm } from "react-hook-form";
import { AddOutline, CloseCircleOutline } from "@makeplane/propel/icons";
// plane imports
import { Input, InputGroup } from "@makeplane/propel/components/input";
import { Select, SelectContent, SelectItem, SelectList, SelectTrigger } from "@makeplane/propel/components/select";
import { EUserPermissions, PROJECT_ROLE_DETAILS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { setToast } from "@plane/blocks/toast";
import { EOnboardingSteps } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
import { PROJECT_MANAGER_ROLE_FLAG_CODE } from "@/components/project/project-manager-access.helpers";
import { fromRoleChoice, workspaceRoleChoices } from "@/components/workspace/role-choice";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
// services
import { WorkspaceService } from "@/services/workspace.service";
import { CommonOnboardingHeader } from "../common";

type Props = {
  handleStepChange: (step: EOnboardingSteps, skipInvites?: boolean) => void;
};

type EmailRole = {
  email: string;
  role: EUserPermissions;
  role_active: boolean;
};

type FormValues = {
  emails: EmailRole[];
};

type InviteMemberFormProps = {
  index: number;
  remove: UseFieldArrayRemove;
  control: Control<FormValues, any>;
  setValue: UseFormSetValue<FormValues>;
  getValues: UseFormGetValues<FormValues>;
  watch: UseFormWatch<FormValues>;
  field: FieldArrayWithId<FormValues, "emails", "id">;
  fields: FieldArrayWithId<FormValues, "emails", "id">[];
  errors: any;
  isInvitationDisabled: boolean;
  setIsInvitationDisabled: (value: boolean) => void;
  roleOptions: TRoleOption[];
};

type TRoleOption = { key: EUserPermissions; i18n_title: string; i18n_description: string };

// services
const workspaceService = new WorkspaceService();
const emailRegex = /^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$/i;

const placeholderEmails = [
  "charlie.taylor@frstflt.com",
  "octave.chanute@frstflt.com",
  "george.spratt@frstflt.com",
  "frank.coffyn@frstflt.com",
  "amos.root@frstflt.com",
  "edward.deeds@frstflt.com",
  "charles.m.manly@frstflt.com",
  "glenn.curtiss@frstflt.com",
  "thomas.selfridge@frstflt.com",
  "albert.zahm@frstflt.com",
];
const InviteMemberInput = observer(function InviteMemberInput(props: InviteMemberFormProps) {
  const {
    control,
    index,
    fields,
    remove,
    errors,
    isInvitationDisabled,
    setIsInvitationDisabled,
    setValue,
    getValues,
    watch,
    roleOptions,
  } = props;

  const { t } = useTranslation();

  const email = watch(`emails.${index}.email`);

  const emailOnChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    if (event.target.value === "") {
      const validEmail = fields.map((_, i) => emailRegex.test(getValues(`emails.${i}.email`))).includes(true);
      if (validEmail) {
        setIsInvitationDisabled(false);
      } else {
        setIsInvitationDisabled(true);
      }

      if (getValues(`emails.${index}.role_active`)) {
        setValue(`emails.${index}.role_active`, false);
      }
    } else {
      if (!getValues(`emails.${index}.role_active`)) {
        setValue(`emails.${index}.role_active`, true);
      }
      if (isInvitationDisabled && emailRegex.test(event.target.value)) {
        setIsInvitationDisabled(false);
      } else if (!isInvitationDisabled && !emailRegex.test(event.target.value)) {
        setIsInvitationDisabled(true);
      }
    }
  };

  const isEmailInvalid = Boolean(errors.emails?.[index]?.email);

  return (
    <div>
      <div className="flex items-center gap-2">
        {/* One bordered control: a borderless email input and a ghost role select behind a divider. */}
        <div className="min-w-0 flex-1">
          <InputGroup size="xl" render={<div className="!pr-px" />}>
            <Controller
              control={control}
              name={`emails.${index}.email`}
              rules={{
                pattern: {
                  value: emailRegex,
                  message: t("onboarding.team.invalid_email"),
                },
              }}
              render={({ field: { value, onChange, ref } }) => (
                <Input
                  size="xl"
                  id={`emails.${index}.email`}
                  name={`emails.${index}.email`}
                  type="text"
                  value={value}
                  onChange={(event) => {
                    emailOnChange(event);
                    onChange(event);
                  }}
                  ref={ref}
                  aria-label={t("email")}
                  aria-invalid={isEmailInvalid || undefined}
                  data-invalid={isEmailInvalid || undefined}
                  placeholder={placeholderEmails[index % placeholderEmails.length]}
                  autoComplete="off"
                />
              )}
            />
            <div aria-hidden="true" className="h-4 shrink-0 border-l border-subtle-1" />
            <div
              className={cn(
                "w-26 shrink-0 [&_button]:w-full",
                !watch(`emails.${index}.role_active`) && "[&_button]:text-placeholder"
              )}
            >
              <Controller
                control={control}
                name={`emails.${index}.role`}
                rules={{ required: true }}
                render={({ field: { value, onChange } }) => (
                  <Select<EUserPermissions>
                    value={value}
                    items={roleOptions.map((role) => ({ value: role.key, label: t(role.i18n_title) }))}
                    onValueChange={(role) => {
                      if (role === null) return;
                      onChange(role);
                      setValue(`emails.${index}.role_active`, true);
                    }}
                  >
                    <SelectTrigger size="lg" variant="ghost" width="fit" aria-label={t("role")} />
                    <SelectContent side="bottom" align="end" sizing="auto">
                      <SelectList>
                        {roleOptions.map((role) => (
                          <SelectItem
                            key={role.key}
                            value={role.key}
                            label={t(role.i18n_title)}
                            description={t(role.i18n_description)}
                          />
                        ))}
                      </SelectList>
                    </SelectContent>
                  </Select>
                )}
              />
            </div>
          </InputGroup>
        </div>
        <IconButton
          variant="ghost"
          size="sm"
          aria-label={t("remove")}
          icon={<Icon icon={CloseCircleOutline} />}
          disabled={fields.length <= 1}
          onClick={() => remove(index)}
        />
      </div>
      {email && !emailRegex.test(email) && (
        <p className="mt-1 text-caption-sm-regular text-danger-primary">{t("onboarding.team.not_an_email")}</p>
      )}
    </div>
  );
});

export const InviteTeamStep = observer(function InviteTeamStep(props: Props) {
  const { handleStepChange } = props;

  const { t } = useTranslation();
  const [isInvitationDisabled, setIsInvitationDisabled] = useState(true);

  const { workspaces } = useWorkspace();
  const workspacesList = Object.values(workspaces ?? {});
  const workspace = workspacesList[0];
  const { allowed: isManagerEnabled } = useWorkspaceFeatureAccess(workspace?.slug, PROJECT_MANAGER_ROLE_FLAG_CODE);
  // this step follows creating the workspace, so the inviter is its admin
  const roleOptions: TRoleOption[] = workspaceRoleChoices(EUserPermissions.ADMIN, isManagerEnabled === true).map(
    ({ key }) => Object.assign({ key }, PROJECT_ROLE_DETAILS[key])
  );

  const {
    control,
    watch,
    getValues,
    setValue,
    handleSubmit,
    formState: { isSubmitting, errors, isValid },
  } = useForm<FormValues>();

  const { fields, append, remove } = useFieldArray({
    control,
    name: "emails",
  });

  const nextStep = async () => {
    await handleStepChange(EOnboardingSteps.INVITE_MEMBERS);
  };

  const onSubmit = async (formData: FormValues) => {
    if (!workspace) return;

    let payload = { ...formData };
    payload = { emails: payload.emails.filter((email) => email.email !== "") };

    await workspaceService
      .inviteWorkspace(workspace.slug, {
        emails: payload.emails.map((email) => Object.assign({ email: email.email }, fromRoleChoice(email.role))),
      })
      .then(async () => {
        setToast({
          type: "success",
          title: t("onboarding.team.sent_title"),
          message: t("onboarding.team.sent"),
        });
        await nextStep();
        return null;
      })
      .catch((err) => {
        setToast({
          type: "error",
          title: t("onboarding.team.error_title"),
          message: err?.error,
        });
      });
  };

  const appendField = () => {
    append({ email: "", role: 15, role_active: false });
  };

  useEffect(() => {
    if (fields.length === 0) {
      append(
        [
          { email: "", role: 15, role_active: false },
          { email: "", role: 15, role_active: false },
          { email: "", role: 15, role_active: false },
        ],
        {
          focusIndex: 0,
        }
      );
    }
  }, [fields, append]);

  return (
    <form
      className="flex flex-col gap-11"
      onSubmit={handleSubmit(onSubmit)}
      onKeyDown={(e) => {
        if (e.code === "Enter") e.preventDefault();
      }}
    >
      <CommonOnboardingHeader title={t("onboarding.team.title")} description={t("onboarding.team.description")} />
      <div className="flex w-full flex-col gap-6">
        <div className="flex flex-col gap-3">
          <div className="space-y-2">
            <div aria-hidden="true" className="flex items-center gap-2 text-body-sm-medium text-secondary">
              {/* mirrors the control below: border, inset, divider and role column */}
              <div className="flex min-w-0 flex-1 items-center gap-(--control-gap-xl) pr-0.5 pl-[calc(var(--field-inset-xl)+1px)]">
                <div className="min-w-0 flex-1">{t("email")}</div>
                <div className="w-px shrink-0" />
                <div className="w-26 shrink-0 px-(--field-inset-lg)">{t("role")}</div>
              </div>
              <div className="size-6 shrink-0" />
            </div>
            <div className="space-y-2">
              {fields.map((field, index) => (
                <InviteMemberInput
                  watch={watch}
                  getValues={getValues}
                  setValue={setValue}
                  isInvitationDisabled={isInvitationDisabled}
                  setIsInvitationDisabled={(value: boolean) => setIsInvitationDisabled(value)}
                  control={control}
                  errors={errors}
                  field={field}
                  fields={fields}
                  index={index}
                  remove={remove}
                  roleOptions={roleOptions}
                  key={field.id}
                />
              ))}
            </div>
          </div>
          <div>
            <Button
              type="button"
              variant="tertiary"
              size="md"
              stretch="auto"
              onClick={appendField}
              icon={<Icon icon={AddOutline} />}
              iconPosition="start"
              label={t("onboarding.team.add_another")}
            />
          </div>
        </div>
        <div className="flex w-full flex-col items-center justify-center gap-4">
          <Button
            variant="primary"
            type="submit"
            size="lg"
            stretch="full"
            disabled={isInvitationDisabled || !isValid || isSubmitting}
            loading={isSubmitting}
            label={t("onboarding.common.continue")}
          />
          <Button variant="ghost" size="lg" stretch="full" onClick={nextStep} label={t("onboarding.team.later")} />
        </div>
      </div>
    </form>
  );
});
