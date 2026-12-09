/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { FC, ReactNode } from "react";
import {
  AlignLeftOutline,
  ArchiveOutline,
  AttachOutline,
  ClockOutline,
  CyclesOutline,
  DocumentationOutline,
  DueDateOutline,
  EstimateOutline,
  GitBranchOutline,
  GlobeOutline,
  GridOutline,
  HashOutline,
  HierarchyOutline,
  InboxOutline,
  IntakeOutline,
  LabelsOutline,
  LinkOutline,
  MembersOutline,
  ModuleOutline,
  PriorityOutline,
  RefreshOutline,
  StartDateOutline,
  StateOutline,
  SubscribeOutline,
  TextOutline,
  TimeTrackingOutline,
  ToDoOutline,
  WorkItemsOutline,
} from "@makeplane/propel/icons";
// components

import { store } from "@/lib/store-context";
import type { TProjectActivity } from "@plane/types";

type ActivityIconMap = {
  [key: string]: FC<{ className?: string }>;
};
export const iconsMap: ActivityIconMap = {
  priority: PriorityOutline,
  archived_at: ArchiveOutline,
  restored: RefreshOutline,
  link: LinkOutline,
  start_date: StartDateOutline,
  target_date: DueDateOutline,
  label: LabelsOutline,
  inbox: InboxOutline,
  description: AlignLeftOutline,
  assignee: MembersOutline,
  attachment: AttachOutline,
  name: TextOutline,
  state: StateOutline,
  estimate: EstimateOutline,
  cycle: CyclesOutline,
  module: ModuleOutline,
  page: DocumentationOutline,
  network: GlobeOutline,
  identifier: HashOutline,
  timezone: ClockOutline,
  is_project_updates_enabled: SubscribeOutline,
  is_epic_enabled: GridOutline,
  is_workflow_enabled: GitBranchOutline,
  is_time_tracking_enabled: TimeTrackingOutline,
  is_issue_type_enabled: ToDoOutline,
  default: HierarchyOutline,
  module_view: ModuleOutline,
  cycle_view: CyclesOutline,
  issue_views_view: WorkItemsOutline,
  page_view: DocumentationOutline,
  intake_view: IntakeOutline,
};

const ACTIVITY_VERBS: Record<string, string> = {
  created: "creó",
  updated: "actualizó",
  removed: "quitó",
  added: "agregó",
  deleted: "eliminó",
  archived: "archivó",
  restored: "restauró",
};

const VIEW_NAMES: Record<string, string> = {
  module_view: "módulos",
  cycle_view: "ciclos",
  issue_views_view: "vistas",
  page_view: "páginas",
  intake_view: "entrada",
};

export const messages = (activity: TProjectActivity): { message: string | ReactNode; customUserName?: string } => {
  const activityType = activity.field;
  const newValue = activity.new_value;
  const oldValue = activity.old_value;
  const verb = activity.verb;
  const workspaceDetail = store.workspaceRoot.getWorkspaceById(activity.workspace);

  const verbText = ACTIVITY_VERBS[verb] ?? verb;
  const getBooleanActionText = (value: string | undefined) => {
    if (value === "true") return "habilitó";
    if (value === "false") return "deshabilitó";
    return verbText;
  };

  switch (activityType) {
    case "priority":
      return {
        message: (
          <>
            estableció la prioridad en <span className="font-medium text-primary">{newValue || "ninguna"}</span>
          </>
        ),
      };
    case "archived_at":
      return {
        message: newValue === "restore" ? "restauró el proyecto" : "archivó el proyecto",
        customUserName: newValue === "archive" ? "Sistema" : undefined,
      };
    case "name":
      return {
        message: (
          <>
            renombró el proyecto a <span className="font-medium text-primary">{newValue}</span>
          </>
        ),
      };
    case "description":
      return {
        message: newValue ? "actualizó la descripción del proyecto" : "quitó la descripción del proyecto",
      };
    case "start_date":
      return {
        message: (
          <>
            {newValue ? (
              <>
                estableció la fecha de inicio en <span className="font-medium text-primary">{newValue}</span>
              </>
            ) : (
              "quitó la fecha de inicio"
            )}
          </>
        ),
      };
    case "target_date":
      return {
        message: (
          <>
            {newValue ? (
              <>
                estableció la fecha objetivo en <span className="font-medium text-primary">{newValue}</span>
              </>
            ) : (
              "quitó la fecha objetivo"
            )}
          </>
        ),
      };
    case "state":
      return {
        message: (
          <>
            cambió el estado a <span className="font-medium text-primary">{newValue || "ninguno"}</span>
          </>
        ),
      };
    case "estimate":
      return {
        message: (
          <>
            {newValue ? (
              <>
                estableció la estimación en <span className="font-medium text-primary">{newValue}</span>
              </>
            ) : (
              <>
                quitó la estimación
                {oldValue && (
                  <>
                    {" "}
                    <span className="font-medium text-primary">{oldValue}</span>
                  </>
                )}
              </>
            )}
          </>
        ),
      };
    case "cycles":
      return {
        message: (
          <>
            <span>
              {verbText} este proyecto {verb === "removed" ? "del" : "al"} ciclo{" "}
            </span>
            {verb !== "removed" ? (
              <a
                href={`/${workspaceDetail?.slug}/projects/${activity.project}/cycles/${activity.new_identifier}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex font-medium text-primary"
              >
                {activity.new_value}
              </a>
            ) : (
              <span className="font-medium text-primary">{activity.old_value || "Ciclo desconocido"}</span>
            )}
          </>
        ),
      };
    case "modules":
      return {
        message: (
          <>
            <span>
              {verbText} este proyecto {verb === "removed" ? "del" : "al"} módulo{" "}
            </span>
            <span className="font-medium text-primary">
              {verb === "removed" ? oldValue : newValue || "Módulo desconocido"}
            </span>
          </>
        ),
      };
    case "labels":
      return {
        message: (
          <>
            {verbText} la etiqueta{" "}
            <span className="font-medium text-primary">{newValue || oldValue || "Etiqueta sin título"}</span>
          </>
        ),
      };
    case "inbox":
      return {
        message: <>{newValue ? "habilitó" : "deshabilitó"} la entrada</>,
      };
    case "page":
      return {
        message: (
          <>
            {newValue ? "creó" : "quitó"} la página del proyecto{" "}
            <span className="font-medium text-primary">{newValue || oldValue || "Página sin título"}</span>
          </>
        ),
      };
    case "network":
      return {
        message: <>{newValue ? "habilitó" : "deshabilitó"} el acceso por red</>,
      };
    case "identifier":
      return {
        message: (
          <>
            actualizó el identificador del proyecto a{" "}
            <span className="font-medium text-primary">{newValue || "ninguno"}</span>
          </>
        ),
      };
    case "timezone":
      return {
        message: (
          <>
            cambió la zona horaria del proyecto a{" "}
            <span className="font-medium text-primary">{newValue || "predeterminada"}</span>
          </>
        ),
      };
    case "module_view":
    case "cycle_view":
    case "issue_views_view":
    case "page_view":
    case "intake_view":
      return {
        message: (
          <>
            {getBooleanActionText(newValue)} la vista de{" "}
            {VIEW_NAMES[activityType] ?? activityType.replace(/_view$/, "").replace(/_/g, " ")}
          </>
        ),
      };
    case "is_project_updates_enabled":
      return {
        message: <>{getBooleanActionText(newValue)} las novedades del proyecto</>,
      };
    case "is_epic_enabled":
      return {
        message: <>{getBooleanActionText(newValue)} las épicas</>,
      };
    case "is_workflow_enabled":
      return {
        message: <>{getBooleanActionText(newValue)} el flujo de trabajo personalizado</>,
      };
    case "is_time_tracking_enabled":
      return {
        message: <>{getBooleanActionText(newValue)} el seguimiento de tiempo</>,
      };
    case "is_issue_type_enabled":
      return {
        message: <>{getBooleanActionText(newValue)} los tipos de ticket</>,
      };
    default:
      return {
        message: `${verbText} ${activityType?.replace(/_/g, " ")} `,
      };
  }
};
