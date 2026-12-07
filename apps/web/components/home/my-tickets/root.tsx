/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useId, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Button as ButtonElement } from "@makeplane/propel/elements/button";
import { EmptyStateCompact } from "@plane/blocks/empty-state";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import type { TIssue } from "@plane/types";
// components
import {
  ActivityTabs,
  getActivityTabId,
  getActivityTabPanelId,
} from "@/components/issues/issue-detail/issue-activity/activity-tabs";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useLabel } from "@/hooks/store/use-label";
import { useProjectState } from "@/hooks/store/use-project-state";
// services
import { UserService } from "@/services/user.service";
// local imports
import { MyTicketRow } from "./row";

const userService = new UserService();

const OPEN_STATE_GROUPS = ["backlog", "unstarted", "started"];
const PAGE_SIZE = 100;
const REFRESH_MS = 30_000;
// puerto del formulario de tickets-bridge, que corre en la misma máquina que plane
const FORM_PORT = 8090;

type TView = "assigned" | "created";

type Props = {
  workspaceSlug: string;
  userId: string;
};

// acá también está el botón pedir algo, que abre el formulario de tickets-bridge (ver FORM_PORT)
/** tickets sin terminar de la persona, con lo más urgente arriba. es lo primero que se ve al entrar. */
export const MyTickets = observer(function MyTickets(props: Props) {
  const { workspaceSlug, userId } = props;
  // states
  const [view, setView] = useState<TView>("assigned");
  const tabIdPrefix = useId();
  // hooks
  const { t } = useTranslation();
  const {
    issue: { getIssueById },
    rootIssueStore,
  } = useIssueDetail();
  const { fetchWorkspaceLabels } = useLabel();
  const { getStateById } = useProjectState();

  useSWR(`HOME_MY_TICKETS_LABELS_${workspaceSlug}`, () => fetchWorkspaceLabels(workspaceSlug), {
    revalidateOnFocus: false,
  });

  const { data, error, mutate } = useSWR(
    `HOME_MY_TICKETS_${workspaceSlug}_${userId}_${view}`,
    async () => {
      const response = await userService.getUserProfileIssues(workspaceSlug, userId, {
        [view === "assigned" ? "assignees" : "created_by"]: userId,
        state_group: OPEN_STATE_GROUPS.join(","),
        order_by: "-priority",
        per_page: PAGE_SIZE,
        cursor: `${PAGE_SIZE}:0:0`,
      });
      const tickets = response.results as TIssue[];
      rootIssueStore.issues.addIssue(tickets);
      return { ids: tickets.map((ticket) => ticket.id), hasMore: response.next_page_results };
    },
    { refreshInterval: REFRESH_MS, revalidateOnFocus: true }
  );

  // se leen del store para que un ticket terminado o reasignado desaparezca en el momento
  const tickets = data?.ids
    .flatMap((id) => getIssueById(id) ?? [])
    .filter((ticket) => {
      const group = getStateById(ticket.state_id)?.group;
      const isOpen = !group || OPEN_STATE_GROUPS.includes(group);
      return isOpen && !ticket.archived_at && (view === "created" || ticket.assignee_ids?.includes(userId));
    });

  return (
    <section className="pt-6">
      <ActivityTabs<TView>
        tabs={[
          { key: "assigned", label: t("notification.filter.assigned") },
          { key: "created", label: t("notification.filter.created") },
        ]}
        activeTab={view}
        onTabChange={setView}
        idPrefix={tabIdPrefix}
        ariaLabel={t("issue.label", { count: 2 })}
        actionsElement={
          <>
            {tickets && tickets.length > 0 && (
              <span className="text-body-sm-regular text-tertiary">
                {tickets.length}
                {data?.hasMore && "+"}
              </span>
            )}
            <ButtonElement
              variant="primary"
              size="sm"
              stretch="auto"
              render={
                <Link
                  href={`${window.location.protocol}//${window.location.hostname}:${FORM_PORT}`}
                  target="_blank"
                  rel="noopener noreferrer"
                />
              }
            >
              {t("home.make_request")}
            </ButtonElement>
          </>
        }
      />
      <div
        id={getActivityTabPanelId(tabIdPrefix)}
        role="tabpanel"
        aria-labelledby={getActivityTabId(tabIdPrefix, view)}
      >
        {tickets ? (
          tickets.length > 0 ? (
            tickets.map((ticket) => <MyTicketRow key={ticket.id} ticket={ticket} workspaceSlug={workspaceSlug} />)
          ) : (
            <div className="py-10">
              <EmptyStateCompact
                assetKey="work-item"
                title={t(`workspace_views.empty_state.${view}.title`)}
                description={t(`workspace_views.empty_state.${view}.description`)}
              />
            </div>
          )
        ) : error ? (
          <div className="flex items-center gap-2 py-6 text-body-sm-regular text-tertiary">
            <span>{t("something_went_wrong")}</span>
            <Button variant="ghost" size="sm" stretch="auto" label={t("common.retry")} onClick={() => void mutate()} />
          </div>
        ) : (
          <Loader className="space-y-2 py-3">
            <Loader.Item width="100%" height="36px" />
            <Loader.Item width="100%" height="36px" />
            <Loader.Item width="100%" height="36px" />
          </Loader>
        )}
        {data?.hasMore && (
          <Link
            href={`/${workspaceSlug}/profile/${userId}/${view}`}
            className="mt-2 inline-block text-body-sm-regular text-accent-primary"
          >
            {t("show_all")}
          </Link>
        )}
      </div>
    </section>
  );
});
