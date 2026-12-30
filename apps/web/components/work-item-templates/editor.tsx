/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { isEqual } from "lodash-es";
import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import useSWR, { useSWRConfig } from "swr";
import { Button } from "@makeplane/propel/components/button";
import { InputField } from "@makeplane/propel/components/input-field";
import { SwitchField } from "@makeplane/propel/components/switch-field";
import { TextAreaField } from "@makeplane/propel/components/text-area-field";
import { Tooltip } from "@makeplane/propel/components/tooltip";
// plane imports
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TWorkItemTemplate } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { LogoSpinner } from "@/components/common/logo-spinner";
import { PageHead } from "@/components/core/page-title";
import { ProjectSelect } from "@/components/dropdowns/project/project-select";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
import useReloadConfirmations from "@/hooks/use-reload-confirmation";
// services
import { WorkItemTemplateService } from "@/services/work-item-template.service";
// local imports
import type { TStepDraft, TTemplateDraft } from "./helper";
import {
  getDraftErrorKey,
  getTemplateErrorKey,
  MAX_STEPS,
  moveStep,
  NEW_TEMPLATE_ID,
  newStep,
  templateKey,
  templatesKey,
  toDraft,
  toPayload,
} from "./helper";
import { STEP_GRID, TemplateStepRow } from "./step-row";
import { StepsTimeline } from "./steps-timeline";

const service = new WorkItemTemplateService();

type TEditorProps = { workspaceSlug: string; template?: TWorkItemTemplate };

const WorkItemTemplateEditor = observer(function WorkItemTemplateEditor({ workspaceSlug, template }: TEditorProps) {
  const { t } = useTranslation();
  const router = useAppRouter();
  const { mutate } = useSWRConfig();
  // states
  const [saved, setSaved] = useState<TTemplateDraft>(() => toDraft(template));
  const [draft, setDraft] = useState<TTemplateDraft>(saved);
  const [isSubmitting, setIsSubmitting] = useState(false);
  // derived values
  const isDisabled = !!template && !template.can_edit;
  const isChanged = !isDisabled && !isEqual(draft, saved);
  const { setShowAlert } = useReloadConfirmations(true, t("work_item_template.leave"));

  useEffect(() => setShowAlert(isChanged), [isChanged, setShowAlert]);

  const change = (changes: Partial<TTemplateDraft>) => setDraft((current) => ({ ...current, ...changes }));
  const changeSteps = (update: (steps: TStepDraft[]) => TStepDraft[]) =>
    setDraft((current) => ({ ...current, steps: update(current.steps) }));

  const move = (key: string, to: number) =>
    changeSteps((steps) => {
      const from = steps.findIndex((step) => step.key === key);
      return from === -1 || to < 0 || to > steps.length ? steps : moveStep(steps, from, to);
    });

  const handleSave = async () => {
    const errorKey = getDraftErrorKey(draft);
    if (errorKey) {
      setToast({ type: "error", title: t("toast.error"), message: t(errorKey) });
      return;
    }
    setIsSubmitting(true);
    try {
      const payload = toPayload(draft);
      const result = template
        ? await service.update(workspaceSlug, template.id, payload)
        : await service.create(workspaceSlug, payload);
      // what was sent is saved; anything typed meanwhile stays a change
      setSaved(draft);
      await mutate(templateKey(workspaceSlug, result.id), result, { revalidate: false });
      void mutate(templatesKey(workspaceSlug));
      setToast({ type: "success", title: t("work_item_template.saved") });
      if (!template) router.replace(`/${workspaceSlug}/work-item-templates/${result.id}`);
    } catch (error) {
      setToast({ type: "error", title: t("toast.error"), message: t(getTemplateErrorKey(error)) });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="flex w-full flex-col gap-6 px-page-x py-6">
      <PageHead title={template?.name ?? t("work_item_template.create")} />
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="min-w-0 truncate text-h4-medium text-primary">
          {template ? template.name : t("work_item_template.create")}
        </h3>
        <div className="ml-auto flex items-center gap-3">
          {isChanged && (
            <span role="status" className="text-caption-md-regular text-tertiary">
              {t("work_item_template.unsaved")}
            </span>
          )}
          {!isDisabled && (
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              loading={isSubmitting}
              disabled={!isChanged}
              onClick={() => void handleSave()}
              label={t("save")}
            />
          )}
        </div>
      </div>
      {isDisabled && <p className="text-body-xs-regular text-tertiary">{t("work_item_template.read_only")}</p>}

      <div className="grid max-w-5xl gap-5 md:grid-cols-2">
        <div className="flex flex-col gap-5">
          <InputField
            size="lg"
            orientation="vertical"
            label={t("work_item_template.name")}
            required
            type="text"
            name="name"
            maxLength={255}
            value={draft.name}
            disabled={isDisabled}
            onChange={(event) => change({ name: event.target.value })}
          />
          <TextAreaField
            size="lg"
            label={t("work_item_template.about")}
            placeholder={t("work_item_template.about_hint")}
            name="description"
            rows={3}
            value={draft.description}
            disabled={isDisabled}
            onChange={(event) => change({ description: event.target.value })}
          />
        </div>
        <div className="flex flex-col gap-5">
          <div className="flex flex-col gap-1.5" data-template-project>
            <span className="text-body-xs-medium text-secondary">{t("work_item_template.default_project")}</span>
            <ProjectSelect
              variant="select-lg"
              value={draft.default_project_id}
              onChange={(default_project_id) => change({ default_project_id: default_project_id || null })}
              placeholder={t("work_item_template.no_project")}
              disabled={isDisabled}
            />
            <span className="text-caption-md-regular text-tertiary">
              {t("work_item_template.default_project_hint")}
            </span>
          </div>
          <SwitchField
            size="md"
            switchSize="sm"
            label={t("work_item_template.link_sequence")}
            description={t("work_item_template.link_sequence_hint")}
            checked={draft.link_sequence}
            disabled={isDisabled}
            onCheckedChange={(link_sequence) => change({ link_sequence })}
          />
          <SwitchField
            size="md"
            switchSize="sm"
            label={t("work_item_template.active")}
            description={t("work_item_template.active_hint")}
            checked={draft.is_active}
            disabled={isDisabled}
            onCheckedChange={(is_active) => change({ is_active })}
          />
        </div>
      </div>

      <div className="grid gap-6 2xl:grid-cols-[minmax(0,1fr)_20rem] 2xl:items-start">
        <section className="flex min-w-0 flex-col gap-2">
          <h4 className="text-body-sm-medium text-primary">{t("work_item_template.steps")}</h4>
          <div className="overflow-x-auto">
            <div className="min-w-[58rem]">
              <div className={cn(STEP_GRID, "border-b border-subtle pb-1 text-caption-md-medium text-tertiary")}>
                <span />
                <span />
                <span>{t("work_item_template.step.name")}</span>
                <span>{t("work_item_template.step.assignee")}</span>
                <span>{t("work_item_template.step.priority")}</span>
                <Tooltip label={t("work_item_template.step.start_hint")}>
                  <span>{t("work_item_template.step.start")}</span>
                </Tooltip>
                <Tooltip label={t("work_item_template.step.days_hint")}>
                  <span>{t("work_item_template.step.days")}</span>
                </Tooltip>
                <span />
              </div>
              <ol>
                {draft.steps.map((step, index) => (
                  <TemplateStepRow
                    key={step.key}
                    workspaceSlug={workspaceSlug}
                    step={step}
                    index={index}
                    isDisabled={isDisabled}
                    onChange={(changes) =>
                      changeSteps((steps) =>
                        steps.map((current) => (current.key === step.key ? { ...current, ...changes } : current))
                      )
                    }
                    onRemove={() => changeSteps((steps) => steps.filter((current) => current.key !== step.key))}
                    onMove={move}
                  />
                ))}
              </ol>
            </div>
          </div>
          {!isDisabled && (
            <div>
              <Button
                variant="secondary"
                size="sm"
                stretch="auto"
                label={t("work_item_template.step.add")}
                disabled={draft.steps.length >= MAX_STEPS}
                onClick={() => changeSteps((steps) => [...steps, newStep(steps.at(-1))])}
              />
            </div>
          )}
        </section>
        {draft.steps.length > 0 && <StepsTimeline steps={draft.steps} />}
      </div>
    </div>
  );
});

type Props = { workspaceSlug: string; templateId: string };

/** Loads the template once: a later refresh must not replace what is being typed. */
export function WorkItemTemplateEditorRoot({ workspaceSlug, templateId }: Props) {
  const { t } = useTranslation();
  const isNew = templateId === NEW_TEMPLATE_ID;
  const { data, error } = useSWR(
    isNew ? null : templateKey(workspaceSlug, templateId),
    () => service.retrieve(workspaceSlug, templateId),
    { revalidateOnFocus: false, revalidateOnReconnect: false }
  );

  if (isNew) return <WorkItemTemplateEditor workspaceSlug={workspaceSlug} />;
  if (error && !data)
    return <p className="px-page-x py-6 text-body-sm-regular text-tertiary">{t("work_item_template.not_found")}</p>;
  if (!data)
    return (
      <div className="grid size-full place-items-center">
        <LogoSpinner />
      </div>
    );
  return <WorkItemTemplateEditor workspaceSlug={workspaceSlug} template={data} />;
}
