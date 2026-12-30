/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { groupBy } from "lodash-es";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
// plane imports
import { StateGroupIcon } from "@plane/blocks/icons";
import { useTranslation } from "@plane/i18n";
import { generateWorkItemLink, renderFormattedDate } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
// services
import { WorkItemTemplateService } from "@/services/work-item-template.service";
// local imports
import { productTasksKey } from "./helper";
import { useCanCreateTasks } from "./use-can-create-tasks";

const service = new WorkItemTemplateService();

type Props = { workspaceSlug: string; projectId: string; productId: string };

/** Tasks that templates created for the product in other projects. They do not count toward its progress. */
export const ProductTemplateTasks = observer(function ProductTemplateTasks(props: Props) {
  const { workspaceSlug, projectId, productId } = props;
  const { t } = useTranslation();
  // the server lists them to those who write in the product's project
  const isReader = useCanCreateTasks(workspaceSlug)(projectId);
  const { data } = useSWR(isReader ? productTasksKey(workspaceSlug, productId) : null, () =>
    service.productTasks(workspaceSlug, projectId, productId)
  );
  const tasks = (data ?? []).filter((task) => !task.same_project);

  if (!tasks.length) return null;

  return (
    <section
      aria-label={t("work_item_template.apply.other_tasks")}
      className="space-y-2 py-3"
      data-product-template-tasks
    >
      <h6 className="text-body-sm-medium text-primary">
        {t("work_item_template.apply.other_tasks")} <span className="text-tertiary">{tasks.length}</span>
      </h6>
      {Object.entries(groupBy(tasks, "project_id")).map(([id, group]) => (
        <div key={id} className="space-y-1">
          <p className="px-2 text-caption-md-medium text-tertiary">{group[0].project_name}</p>
          <ul>
            {group.map((task) => (
              <li key={task.id}>
                <Link
                  href={generateWorkItemLink({
                    workspaceSlug,
                    projectId: task.project_id,
                    issueId: task.id,
                    projectIdentifier: task.project_identifier,
                    sequenceId: task.sequence_id,
                  })}
                  className="flex items-center gap-2 rounded-md px-2 py-1.5 text-body-xs-regular hover:bg-layer-1"
                >
                  <span className="shrink-0 text-tertiary">
                    {task.project_identifier}-{task.sequence_id}
                  </span>
                  <span className="min-w-0 flex-1 truncate text-primary" title={task.name}>
                    {task.name}
                  </span>
                  {task.state && (
                    <span className="flex max-w-32 shrink-0 items-center gap-1 text-secondary">
                      <StateGroupIcon stateGroup={task.state.group} color={task.state.color} />
                      <span className="truncate">{task.state.name}</span>
                    </span>
                  )}
                  {task.assignee_ids.length > 0 && <ButtonAvatars showTooltip={false} userIds={task.assignee_ids} />}
                  {task.target_date && (
                    <span className="shrink-0 text-tertiary" title={t("work_item_template.apply.due")}>
                      {renderFormattedDate(task.target_date)}
                    </span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  );
});
