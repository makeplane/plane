/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useEffect, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { InfoOutline, LockOutline } from "@makeplane/propel/icons";
import { FieldLabel } from "@makeplane/propel/elements/field";
import { InputField } from "@makeplane/propel/components/input-field";
import { TextAreaField } from "@makeplane/propel/components/text-area-field";
import type { TNetworkChoice } from "@plane/constants";
import { NETWORK_CHOICES } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { EmojiPicker, Logo } from "@plane/blocks/emoji-icon-picker";
import { setToast } from "@plane/blocks/toast";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { EFileAssetType } from "@plane/types";
import type { IProject, IWorkspace } from "@plane/types";
import { Select } from "@plane/blocks/select";
import { renderFormattedDate } from "@plane/utils";
import { CoverImage } from "@/components/common/cover-image";
import { ImagePickerPopover } from "@/components/core/image-picker-popover";
import { TimezoneSelect } from "@/components/global";
// helpers
import { handleCoverImageChange } from "@/helpers/cover-image.helper";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useUserProfile } from "@/hooks/store/user";
import { usePlatformOS } from "@/hooks/use-platform-os";
import { useWorkspaceFeatureFlag } from "@/hooks/use-workspace-feature-flag";
// services
import { ProjectService } from "@/services/project";
// local imports
import { ProjectCurrencyField } from "./currency/field";
import { ProjectNetworkIcon } from "./project-network-icon";

export interface IProjectDetailsForm {
  project: IProject;
  workspaceSlug: string;
  projectId: string;
  isAdmin: boolean;
}
const projectService = new ProjectService();

export const ProjectDetailsForm = observer(function ProjectDetailsForm(props: IProjectDetailsForm) {
  const { project, workspaceSlug, projectId, isAdmin } = props;
  const { t } = useTranslation();
  // states
  const [isOpen, setIsOpen] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  // store hooks
  const { updateProject } = useProject();
  const { calendarSystem } = useUserProfile();
  const { isMobile } = usePlatformOS();
  const isCurrencyEnabled = useWorkspaceFeatureFlag(workspaceSlug)("project_currency");

  // form info
  const {
    handleSubmit,
    watch,
    control,
    setValue,
    setError,
    reset,
    formState: { errors },
    getValues,
  } = useForm<IProject>({
    defaultValues: {
      ...project,
      workspace: (project.workspace as IWorkspace).id,
    },
  });
  // derived values
  const currentNetwork = NETWORK_CHOICES.find((n) => n.key === project?.network);
  const coverImage = watch("cover_image_url");

  useEffect(() => {
    if (project && projectId !== getValues("id")) {
      reset({
        ...project,
        workspace: (project.workspace as IWorkspace).id,
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project, projectId]);

  // handlers
  const handleIdentifierChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const { value } = event.target;
    const alphanumericValue = value.replace(/[^a-zA-Z0-9]/g, "");
    const formattedValue = alphanumericValue.toUpperCase();
    setValue("identifier", formattedValue);
  };

  const handleUpdateChange = async (payload: Partial<IProject>) => {
    if (!workspaceSlug || !project) return;
    return updateProject(workspaceSlug.toString(), project.id, payload)
      .then(() => {
        setToast({
          type: "success",
          title: t("toast.success"),
          message: t("project_settings.general.toast.success"),
        });
        return;
      })
      .catch((err) => {
        try {
          // Handle the new error format where codes are nested in arrays under field names
          const errorData = err ?? {};

          const nameError = errorData.name?.includes("PROJECT_NAME_ALREADY_EXIST");
          const identifierError = errorData?.identifier?.includes("PROJECT_IDENTIFIER_ALREADY_EXIST");
          const nameSpecialCharError = errorData?.name?.includes("PROJECT_NAME_CANNOT_CONTAIN_SPECIAL_CHARACTERS");

          if (nameError || identifierError || nameSpecialCharError) {
            if (nameError) {
              setToast({
                type: "error",
                title: t("toast.error"),
                message: t("project_name_already_taken"),
              });
            }

            if (identifierError) {
              setToast({
                type: "error",
                title: t("toast.error"),
                message: t("project_identifier_already_taken"),
              });
            }

            if (nameSpecialCharError) {
              setToast({
                type: "error",
                title: t("toast.error"),
                message: t("project_name_cannot_contain_special_characters"),
              });
            }
          } else {
            setToast({
              type: "error",
              title: t("toast.error"),
              message: t("something_went_wrong"),
            });
          }
        } catch (error) {
          // Fallback error handling if the error processing fails
          console.error("Error processing API error:", error);
          setToast({
            type: "error",
            title: t("toast.error"),
            message: t("something_went_wrong"),
          });
        }
      });
  };

  const onSubmit = async (formData: IProject) => {
    if (!workspaceSlug) return;
    setIsLoading(true);
    const payload: Partial<IProject> = {
      name: formData.name,
      network: formData.network,
      identifier: formData.identifier,
      description: formData.description,

      logo_props: formData.logo_props,
      timezone: formData.timezone,
    };

    // Handle cover image changes
    try {
      const coverImagePayload = await handleCoverImageChange(project.cover_image_url, formData.cover_image_url, {
        workspaceSlug: workspaceSlug.toString(),
        entityIdentifier: project.id,
        entityType: EFileAssetType.PROJECT_COVER,
        isUserAsset: false,
      });

      if (coverImagePayload) {
        Object.assign(payload, coverImagePayload);
      }
    } catch (error) {
      console.error("Error handling cover image:", error);
      setToast({
        type: "error",
        title: t("toast.error"),
        message: error instanceof Error ? error.message : "Failed to process cover image",
      });
      setIsLoading(false);
      return;
    }

    if (project.identifier !== formData.identifier)
      await projectService
        .checkProjectIdentifierAvailability(workspaceSlug, payload.identifier ?? "")
        .then(async (res) => {
          if (res.exists) setError("identifier", { message: t("common.identifier_already_exists") });
          else await handleUpdateChange(payload);
          return;
        });
    else await handleUpdateChange(payload);
    setTimeout(() => {
      setIsLoading(false);
    }, 300);
  };

  return (
    <form onSubmit={handleSubmit(onSubmit)}>
      <div className="relative h-44 w-full">
        <div className="absolute inset-0 rounded-md bg-gradient-to-t from-black/80 via-black/50 to-transparent" />
        <CoverImage src={coverImage} alt="Project cover image" className="h-44 w-full rounded-md" />
        <div className="absolute bottom-4 z-5 flex w-full items-end justify-between gap-3 px-4">
          <div className="flex flex-grow gap-3 truncate">
            <Controller
              control={control}
              name="logo_props"
              render={({ field: { value, onChange } }) => (
                <EmojiPicker
                  iconType="material"
                  closeOnSelect={false}
                  isOpen={isOpen}
                  handleToggle={(val: boolean) => setIsOpen(val)}
                  className="flex items-center justify-center"
                  buttonClassName="flex size-[52px] shrink-0 items-center justify-center rounded-lg bg-layer-3/50"
                  label={<Logo logo={value} size={28} />}
                  // TODO: fix types
                  onChange={(val: any) => {
                    let logoValue = {};

                    if (val?.type === "emoji")
                      logoValue = {
                        value: val.value,
                      };
                    else if (val?.type === "icon") logoValue = val.value;

                    onChange({
                      in_use: val?.type,
                      [val?.type]: logoValue,
                    });
                    setIsOpen(false);
                  }}
                  defaultIconColor={value?.in_use && value.in_use === "icon" ? value?.icon?.color : undefined}
                  defaultOpen={value.in_use && value.in_use === "emoji" ? "emoji" : "icon"}
                  disabled={!isAdmin}
                />
              )}
            />
            <div className="flex flex-col gap-1 truncate text-on-color">
              <span className="truncate text-body-md-semibold">{watch("name")}</span>
              <span className="flex items-center gap-2 text-body-xs-regular">
                <span>{watch("identifier")} .</span>
                <span className="flex items-center gap-1.5">
                  {project.network === 0 && <LockOutline className="h-2.5 w-2.5 text-on-color" />}
                  {currentNetwork && t(currentNetwork?.i18n_label)}
                </span>
              </span>
            </div>
          </div>
          <div className="flex flex-shrink-0 justify-center">
            <div>
              <Controller
                control={control}
                name="cover_image_url"
                render={({ field: { value, onChange } }) => (
                  <ImagePickerPopover
                    label={t("change_cover")}
                    control={control}
                    onChange={onChange}
                    value={value ?? null}
                    disabled={!isAdmin}
                    projectId={project.id}
                  />
                )}
              />
            </div>
          </div>
        </div>
      </div>
      <div className="mt-8 flex flex-col gap-8">
        <Controller
          control={control}
          name="name"
          rules={{
            required: t("name_is_required"),
            maxLength: {
              value: 255,
              message: "Project name should be less than 255 characters",
            },
          }}
          render={({ field: { value, onChange, ref } }) => (
            <InputField
              size="lg"
              orientation="vertical"
              id="name"
              name="name"
              type="text"
              label={t("common.project_name")}
              ref={ref}
              value={value}
              onChange={onChange}
              error={errors?.name?.message}
              placeholder={t("common.project_name")}
              disabled={!isAdmin}
            />
          )}
        />
        <Controller
          name="description"
          control={control}
          render={({ field: { value, onChange } }) => (
            <TextAreaField
              size="lg"
              resize="none"
              autoResize
              maxRows={8}
              id="description"
              name="description"
              label={t("description")}
              value={value}
              placeholder={t("project_description_placeholder")}
              onChange={onChange}
              error={errors?.description?.message}
              disabled={!isAdmin}
            />
          )}
        />
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <div>
            <Controller
              control={control}
              name="identifier"
              rules={{
                required: t("project_id_is_required"),
                validate: (value) => /^[ÇŞĞIİÖÜA-Z0-9]+$/.test(value.toUpperCase()) || t("project_id_allowed_char"),
                minLength: {
                  value: 1,
                  message: t("project_id_min_char"),
                },
                maxLength: {
                  value: 10,
                  message: t("project_id_max_char"),
                },
              }}
              render={({ field: { value, ref } }) => (
                <InputField
                  size="lg"
                  orientation="vertical"
                  id="identifier"
                  name="identifier"
                  type="text"
                  label="Project ID"
                  value={value}
                  onChange={handleIdentifierChange}
                  ref={ref}
                  error={errors?.identifier?.message}
                  placeholder={t("project_settings.general.enter_project_id")}
                  disabled={!isAdmin}
                  endIcon={
                    <Tooltip
                      label={t("project_id_tooltip_content")}
                      layout="stacked"
                      side="right"
                      align="start"
                      disabled={isMobile}
                    >
                      <span className="flex cursor-pointer items-center">
                        <InfoOutline className="size-4 text-placeholder" />
                      </span>
                    </Tooltip>
                  }
                />
              )}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <FieldLabel size="lg" inset={false} htmlFor="project-network">
              {t("workspace_projects.network.label")}
            </FieldLabel>
            <Controller
              name="network"
              control={control}
              render={({ field: { value, onChange } }) => {
                const selectedNetwork = NETWORK_CHOICES.find((n) => n.key === value);
                return (
                  <Select<TNetworkChoice>
                    getValues={() => NETWORK_CHOICES}
                    value={selectedNetwork ?? null}
                    onChange={(key) => onChange(Number(key))}
                    getOptionValue={(network) => String(network.key)}
                    getOptionLabel={(network) => t(network.i18n_label)}
                    getOptionIcon={(network) => (
                      <ProjectNetworkIcon iconKey={network.iconKey} className="mt-0.5 size-4 shrink-0" />
                    )}
                    getOptionDescription={(network) => t(network.description)}
                    placeholder={t("select_network")}
                    showSearch={false}
                    pinSelected={false}
                    contentSizing="anchor"
                    disabled={!isAdmin}
                    estimateItemSize={64}
                  >
                    <Select.Trigger<TNetworkChoice>
                      id="project-network"
                      variant="select-lg"
                      className="font-medium"
                      disabled={!isAdmin}
                      prependIcon={(networks) =>
                        networks[0] ? (
                          <ProjectNetworkIcon iconKey={networks[0].iconKey} className="h-3.5 w-3.5" />
                        ) : undefined
                      }
                    >
                      {(networks) => (
                        <span className="min-w-0 grow truncate text-left">
                          {networks[0] ? t(networks[0].i18n_label) : t("select_network")}
                        </span>
                      )}
                    </Select.Trigger>
                  </Select>
                );
              }}
            />
          </div>
          {/* side by side while both fit at their own width, one under the other otherwise */}
          <div className="col-span-full flex flex-wrap gap-6">
            <div className="min-w-0 flex-1 basis-72 [&_[role=combobox]]:min-w-0">
              <Controller
                name="timezone"
                control={control}
                rules={{ required: t("project_settings.general.please_select_a_timezone") }}
                render={({ field: { value, onChange } }) => (
                  <>
                    <TimezoneSelect
                      fieldLabel={t("common.project_timezone")}
                      errorMessage={errors.timezone?.message}
                      value={value}
                      onChange={(timezone: string) => {
                        onChange(timezone);
                      }}
                      label={t("common.project_timezone")}
                      error={Boolean(errors.timezone)}
                      buttonClassName="!border-subtle !shadow-none font-medium rounded-md"
                      disabled={!isAdmin}
                    />
                  </>
                )}
              />
            </div>
            {isCurrencyEnabled && (
              <div className="min-w-0 flex-1 basis-72 *:w-full [&_[role=combobox]]:w-full [&_[role=combobox]]:min-w-0">
                <ProjectCurrencyField workspaceSlug={workspaceSlug} project={project} disabled={!isAdmin} />
              </div>
            )}
          </div>
        </div>
        <div className="flex items-center justify-between py-2">
          <>
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              type="submit"
              label={isLoading ? t("updating") : t("common.update_project")}
              loading={isLoading}
              disabled={!isAdmin}
            />
            <span className="text-body-xs-regular text-placeholder italic">
              {t("common.created_on")} {renderFormattedDate(project?.created_at, undefined, calendarSystem)}
            </span>
          </>
        </div>
      </div>
    </form>
  );
});
