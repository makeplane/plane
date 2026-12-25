/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
import { AISkillService } from "@plane/services";
import type { TAIInstructions } from "@plane/types";

const service = new AISkillService();

type TEditorProps = {
  label: string;
  value: string;
  maxLength: number;
  onSave: (text: string) => Promise<boolean>;
};

function InstructionEditor({ label, value, maxLength, onSave }: TEditorProps) {
  const { t } = useTranslation();
  const [text, setText] = useState(value);
  const [state, setState] = useState<"idle" | "busy" | "saved" | "failed">("idle");

  return (
    <div className="flex flex-col gap-2">
      <textarea
        dir="auto"
        rows={5}
        maxLength={maxLength}
        value={text}
        aria-label={label}
        placeholder={t("assistant.instructions.placeholder")}
        className="w-full rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm-regular text-primary outline-none focus:border-accent-strong"
        onChange={(event) => {
          setText(event.target.value);
          setState("idle");
        }}
      />
      <div className="flex items-center gap-3">
        <Button
          variant="primary"
          stretch="auto"
          size="sm"
          label={t("assistant.skills.save")}
          disabled={state === "busy" || text.trim() === value}
          onClick={async () => {
            setState("busy");
            setState((await onSave(text)) ? "saved" : "failed");
          }}
        />
        {state === "saved" && (
          <span className="text-body-xs-regular text-tertiary">{t("assistant.instructions.saved")}</span>
        )}
        {state === "failed" && (
          <span className="text-body-xs-regular text-danger-primary">{t("assistant.skills.failed")}</span>
        )}
      </div>
    </div>
  );
}

/** What the workspace's managers tell every assistant, for the workspace and per project. */
export function AIWorkspaceInstructions({ workspaceSlug }: { workspaceSlug: string }) {
  const { t } = useTranslation();
  const { data, error, mutate } = useSWR<TAIInstructions>(
    ["AI_INSTRUCTIONS", workspaceSlug],
    () => service.instructions(workspaceSlug),
    { shouldRetryOnError: false }
  );
  const [projectId, setProjectId] = useState("");

  if (error || !data) return null;

  const project = data.projects.find((row) => row.id === projectId);
  const save = (id?: string) => async (text: string) => {
    try {
      await mutate(await service.saveInstruction(workspaceSlug, text, id), { revalidate: false });
      return true;
    } catch {
      return false;
    }
  };

  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h3 className="text-body-md-semibold text-primary">{t("assistant.instructions.title")}</h3>
        <p className="text-body-xs-regular text-secondary">{t("assistant.instructions.description")}</p>
        <p className="text-body-xs-regular text-tertiary">{t("assistant.instructions.limits")}</p>
      </div>
      <h4 className="text-body-sm-semibold text-secondary">{t("assistant.instructions.workspace")}</h4>
      <InstructionEditor
        label={t("assistant.instructions.workspace")}
        value={data.workspace}
        maxLength={data.max_length}
        onSave={save()}
      />
      <h4 className="text-body-sm-semibold text-secondary">{t("assistant.instructions.project")}</h4>
      <select
        className="max-w-sm rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm-regular text-primary"
        aria-label={t("assistant.instructions.project")}
        value={projectId}
        onChange={(event) => setProjectId(event.target.value)}
      >
        <option value="">{t("assistant.instructions.choose_project")}</option>
        {data.projects.map((row) => (
          <option key={row.id} value={row.id}>
            {row.text ? `${row.name} ✓` : row.name}
          </option>
        ))}
      </select>
      {project && (
        <InstructionEditor
          key={project.id}
          label={project.name}
          value={project.text}
          maxLength={data.max_length}
          onSave={save(project.id)}
        />
      )}
    </section>
  );
}
