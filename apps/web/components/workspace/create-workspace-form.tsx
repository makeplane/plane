/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Dispatch, SetStateAction } from "react";
import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { Controller, useForm } from "react-hook-form";
import { Field } from "@makeplane/propel/components/field";
import { Input, InputGroup } from "@makeplane/propel/components/input";
import { ORGANIZATION_SIZE, RESTRICTED_URLS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Button } from "@makeplane/propel/components/button";
import { setToast } from "@plane/blocks/toast";
import type { IWorkspace } from "@plane/types";
// ui
import { Select } from "@plane/blocks/select";
import { validateWorkspaceName, validateSlug } from "@plane/utils";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { WorkspaceService } from "@/services/workspace.service";

type Props = {
  onSubmit?: (res: IWorkspace) => Promise<void>;
  defaultValues: {
    name: string;
    slug: string;
    organization_size: string;
  };
  setDefaultValues: Dispatch<SetStateAction<Pick<IWorkspace, "name" | "slug" | "organization_size">>>;
  secondaryButton?: React.ReactNode;
  primaryButtonText?: {
    loading: string;
    default: string;
  };
};

const workspaceService = new WorkspaceService();

export const CreateWorkspaceForm = observer(function CreateWorkspaceForm(props: Props) {
  const { t } = useTranslation();
  const {
    onSubmit,
    defaultValues,
    setDefaultValues,
    secondaryButton,
    primaryButtonText = {
      loading: "workspace_creation.button.loading",
      default: "workspace_creation.button.default",
    },
  } = props;
  // states
  const [slugError, setSlugError] = useState(false);
  const [invalidSlug, setInvalidSlug] = useState(false);
  // router
  const router = useAppRouter();
  // store hooks
  const { createWorkspace } = useWorkspace();
  // form info
  const {
    handleSubmit,
    control,
    setValue,
    getValues,
    formState: { errors, isSubmitting, isValid },
  } = useForm<IWorkspace>({ defaultValues, mode: "onChange" });

  const handleCreateWorkspace = async (formData: IWorkspace) => {
    try {
      const res = (await workspaceService.workspaceSlugCheck(formData.slug)) as { status: boolean };
      if (res.status === true && !RESTRICTED_URLS.includes(formData.slug)) {
        setSlugError(false);
        try {
          const workspaceResponse = await createWorkspace(formData);
          setToast({
            type: "success",
            title: t("workspace_creation.toast.success.title"),
            message: t("workspace_creation.toast.success.message"),
          });

          if (onSubmit) await onSubmit(workspaceResponse);
        } catch {
          setToast({
            type: "error",
            title: t("workspace_creation.toast.error.title"),
            message: t("workspace_creation.toast.error.message"),
          });
        }
      } else {
        setSlugError(true);
      }
    } catch {
      setToast({
        type: "error",
        title: t("workspace_creation.toast.error.title"),
        message: t("workspace_creation.toast.error.message"),
      });
    }
  };

  useEffect(
    () => () => {
      // when the component unmounts set the default values to whatever user typed in
      setDefaultValues(getValues());
    },
    [getValues, setDefaultValues]
  );

  return (
    <form
      className="space-y-6 sm:space-y-9"
      onSubmit={(e) => {
        void handleSubmit(handleCreateWorkspace)(e);
      }}
    >
      <div className="space-y-6 sm:space-y-7">
        <div className="flex flex-col gap-2 text-body-xs-regular">
          <label htmlFor="workspaceName">
            {t("workspace_creation.form.name.label")}
            <span className="ms-0.5 text-danger-primary">*</span>
          </label>
          <div className="flex flex-col gap-1">
            <Controller
              control={control}
              name="name"
              rules={{
                required: t("common.errors.required"),
                validate: (value) =>
                  validateWorkspaceName(value, true) === true || t("onboarding.workspace.name_invalid"),
                maxLength: {
                  value: 80,
                  message: t("workspace_creation.errors.validation.name_length"),
                },
              }}
              render={({ field: { value, ref, onChange } }) => (
                <Field name="workspaceName" invalid={Boolean(errors.name)}>
                  <InputGroup size="2xl">
                    <Input
                      size="2xl"
                      id="workspaceName"
                      type="text"
                      value={value}
                      onChange={(e) => {
                        onChange(e.target.value);
                        setValue("name", e.target.value);
                        setValue("slug", e.target.value.toLocaleLowerCase().trim().replace(/ /g, "-"), {
                          shouldValidate: true,
                        });
                      }}
                      ref={ref}
                      placeholder={t("workspace_creation.form.name.placeholder")}
                    />
                  </InputGroup>
                </Field>
              )}
            />
            <span className="text-caption-sm-regular text-danger-primary">{errors?.name?.message}</span>
          </div>
        </div>
        <div className="flex flex-col gap-2 text-body-xs-regular">
          <label htmlFor="workspaceUrl">
            {t("workspace_creation.form.url.label")}
            <span className="ms-0.5 text-danger-primary">*</span>
          </label>
          <Controller
            control={control}
            name="slug"
            rules={{
              required: t("common.errors.required"),
              maxLength: {
                value: 48,
                message: t("workspace_creation.errors.validation.url_length"),
              },
            }}
            render={({ field: { onChange, value, ref } }) => (
              <Field name="workspaceUrl" invalid={invalidSlug || Boolean(errors.slug)}>
                <InputGroup size="2xl">
                  <span className="text-caption-md-regular whitespace-nowrap text-secondary">
                    {window && window.location.host}/
                  </span>
                  <Input
                    size="2xl"
                    id="workspaceUrl"
                    type="text"
                    value={value.toLocaleLowerCase().trim().replace(/ /g, "-")}
                    onChange={(e) => {
                      const validation = validateSlug(e.target.value);
                      if (validation === true) setInvalidSlug(false);
                      else setInvalidSlug(true);
                      onChange(e.target.value.toLowerCase());
                    }}
                    ref={ref}
                    placeholder={t("workspace_creation.form.url.placeholder")}
                  />
                </InputGroup>
              </Field>
            )}
          />
          {slugError && (
            <p className="-mt-3 text-body-xs-regular text-danger-primary">
              {t("workspace_creation.errors.validation.url_already_taken")}
            </p>
          )}
          {invalidSlug && (
            <p className="text-body-xs-regular text-danger-primary">
              {t("workspace_creation.errors.validation.url_alphanumeric")}
            </p>
          )}
          {errors.slug && <span className="text-caption-sm-regular text-danger-primary">{errors.slug.message}</span>}
        </div>
        <div className="flex flex-col gap-2 text-body-xs-regular">
          <span>
            {t("workspace_creation.form.organization_size.label")}
            <span className="ms-0.5 text-danger-primary">*</span>
          </span>
          <div className="w-full">
            <Controller
              name="organization_size"
              control={control}
              rules={{ required: t("common.errors.required") }}
              render={({ field: { value, onChange } }) => (
                <Select<string>
                  value={ORGANIZATION_SIZE.find((item) => item === value) ?? null}
                  onChange={onChange}
                  getValues={() => ORGANIZATION_SIZE}
                  getOptionValue={(item) => item}
                  getOptionLabel={(item) => (item === "Just myself" ? t("onboarding.workspace.only_me") : item)}
                  showSearch={false}
                  pinSelected={false}
                  placeholder={t("workspace_creation.form.organization_size.placeholder")}
                >
                  <Select.Trigger<string> variant="select-2xl">
                    {(selected) => (
                      <span className="grow truncate text-start">
                        {selected[0] === "Just myself"
                          ? t("onboarding.workspace.only_me")
                          : (selected[0] ?? t("workspace_creation.form.organization_size.placeholder"))}
                      </span>
                    )}
                  </Select.Trigger>
                </Select>
              )}
            />
            {errors.organization_size && (
              <span className="text-body-xs-regular text-danger-primary">{errors.organization_size.message}</span>
            )}
          </div>
        </div>
      </div>
      <div className="flex items-center gap-4">
        {secondaryButton}
        <Button
          variant="primary"
          type="submit"
          size="lg"
          stretch="auto"
          label={isSubmitting ? t(primaryButtonText.loading) : t(primaryButtonText.default)}
          disabled={!isValid}
          loading={isSubmitting}
        />
        {!secondaryButton && (
          <Button
            variant="secondary"
            type="button"
            size="lg"
            stretch="auto"
            label={t("common.go_back")}
            onClick={() => router.back()}
          />
        )}
      </div>
    </form>
  );
});
