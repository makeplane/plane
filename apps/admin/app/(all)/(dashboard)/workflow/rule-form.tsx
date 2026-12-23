/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import type { TWorkflowRule, TWorkflowStateGroup } from "@plane/types";
import {
  canCompleteDuplicate,
  draftError,
  toDraft,
  toPayload,
  WORKFLOW_CHANNELS,
  WORKFLOW_PRIORITIES,
  WORKFLOW_RECIPIENTS,
  WORKFLOW_STATE_GROUPS,
  WORKFLOW_TRIGGERS,
  type TRuleDraft,
} from "@/lib/workflow-rule-form";

import { BillingSection } from "../billing/components/billing-layout";
import { useBillingFormat } from "../billing/use-billing-format";
import { getErrorMessage } from "../billing/utils";
import { Check, toggled, workflowRuleService } from "./shared";

type TProps = { rule?: TWorkflowRule; onCancel: () => void; onSaved: () => void };

const GROUP_CLASS = "flex flex-col gap-2 border-t border-subtle pt-3";
const LEGEND_CLASS = "text-body-sm-medium text-primary";

export function RuleForm({ rule, onCancel, onSaved }: TProps) {
  const { t } = useBillingFormat();
  const [draft, setDraft] = useState<TRuleDraft>(() => toDraft(rule));
  const [message, setMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const change = (part: Partial<TRuleDraft>) => {
    setDraft((current) => ({ ...current, ...part }));
    setMessage(null);
  };

  const save = async () => {
    const error = draftError(draft);
    if (error) return setMessage(t(error));
    setSaving(true);
    try {
      if (rule) await workflowRuleService.update(rule.id, toPayload(draft));
      else await workflowRuleService.create(toPayload(draft));
      onSaved();
    } catch (err) {
      setMessage(getErrorMessage(err, t("rules.save_failed")));
    } finally {
      setSaving(false);
    }
  };

  return (
    <BillingSection title={rule ? t("rules.form.edit_title") : t("rules.form.new_title")}>
      <label className="flex max-w-md flex-col gap-1">
        <span className="text-13 text-tertiary">{t("rules.form.name")}</span>
        <Input size="lg" value={draft.name} onChange={(event) => change({ name: event.target.value })} />
      </label>

      <fieldset className={GROUP_CLASS}>
        <legend className={LEGEND_CLASS}>{t("rules.form.when")}</legend>
        <div className="flex flex-wrap gap-4">
          {WORKFLOW_TRIGGERS.map((trigger) => (
            <label key={trigger} className="flex items-center gap-2 text-body-xs-regular text-primary">
              <input
                type="radio"
                name="workflow-trigger"
                checked={draft.trigger === trigger}
                onChange={() => change({ trigger })}
              />
              {t(trigger === "work_item.overdue" ? "rules.trigger.overdue" : "rules.trigger.state_changed")}
            </label>
          ))}
        </div>
        {draft.trigger === "work_item.overdue" ? (
          <div className="flex flex-wrap gap-3">
            <label className="flex flex-col gap-1">
              <span className="text-13 text-tertiary">{t("rules.form.from_hours")}</span>
              <Input
                size="lg"
                type="number"
                min={1}
                value={draft.fromHours}
                onChange={(event) => change({ fromHours: event.target.value })}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-13 text-tertiary">{t("rules.form.to_hours")}</span>
              <Input
                size="lg"
                type="number"
                min={1}
                value={draft.toHours}
                onChange={(event) => change({ toHours: event.target.value })}
              />
            </label>
          </div>
        ) : (
          <label className="flex max-w-xs flex-col gap-1">
            <span className="text-13 text-tertiary">{t("rules.form.state_group")}</span>
            <select
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-xs-regular text-primary"
              value={draft.stateGroup}
              onChange={(event) => change({ stateGroup: event.target.value as TWorkflowStateGroup })}
            >
              {WORKFLOW_STATE_GROUPS.map((group) => (
                <option key={group} value={group}>
                  {t(`rules.state.${group}`)}
                </option>
              ))}
            </select>
          </label>
        )}
      </fieldset>

      <fieldset className={GROUP_CLASS}>
        <legend className={LEGEND_CLASS}>{t("rules.form.only_if")}</legend>
        <span className="text-13 text-tertiary">{t("rules.form.priorities")}</span>
        <div className="flex flex-wrap gap-4">
          {WORKFLOW_PRIORITIES.map((priority) => (
            <Check
              key={priority}
              label={t(`rules.priority.${priority}`)}
              checked={draft.priorities.includes(priority)}
              onChange={(on) => change({ priorities: toggled(WORKFLOW_PRIORITIES, draft.priorities, priority, on) })}
            />
          ))}
        </div>
        <Check
          label={t("rules.form.single_duplicate")}
          checked={draft.singleDuplicate}
          onChange={(singleDuplicate) => change({ singleDuplicate })}
        />
      </fieldset>

      <fieldset className={GROUP_CLASS}>
        <legend className={LEGEND_CLASS}>{t("rules.form.then")}</legend>
        <Check label={t("rules.form.notify")} checked={draft.notify} onChange={(notify) => change({ notify })} />
        {draft.notify && (
          <div className="ms-6 flex flex-col gap-2">
            <span className="text-13 text-tertiary">{t("rules.form.recipients")}</span>
            <div className="flex flex-wrap gap-4">
              {WORKFLOW_RECIPIENTS.map((recipient) => (
                <Check
                  key={recipient}
                  label={t(`rules.recipient.${recipient}`)}
                  checked={draft.recipients.includes(recipient)}
                  onChange={(on) =>
                    change({ recipients: toggled(WORKFLOW_RECIPIENTS, draft.recipients, recipient, on) })
                  }
                />
              ))}
            </div>
            <span className="text-13 text-tertiary">{t("rules.form.channels")}</span>
            <div className="flex flex-wrap gap-4">
              {WORKFLOW_CHANNELS.map((channel) => (
                <Check
                  key={channel}
                  label={t(`rules.channel.${channel}`)}
                  checked={draft.channels.includes(channel)}
                  onChange={(on) => change({ channels: toggled(WORKFLOW_CHANNELS, draft.channels, channel, on) })}
                />
              ))}
            </div>
            <span className="text-13 text-tertiary">{t("rules.form.paid_hint")}</span>
          </div>
        )}
        {canCompleteDuplicate(draft) && (
          <Check
            label={t("rules.form.complete_duplicate")}
            checked={draft.completeDuplicate}
            onChange={(completeDuplicate) => change({ completeDuplicate })}
          />
        )}
      </fieldset>

      {message && <p className="text-body-xs-regular text-danger-primary">{message}</p>}
      <div className="flex gap-2">
        <Button
          variant="primary"
          stretch="auto"
          size="lg"
          label={rule ? t("common.save") : t("rules.form.create")}
          loading={saving}
          onClick={save}
        />
        <Button variant="secondary" stretch="auto" size="lg" label={t("common.cancel")} onClick={onCancel} />
      </div>
    </BillingSection>
  );
}
