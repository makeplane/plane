/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import { setPromiseToast } from "@plane/blocks/toast";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import type { IProject } from "@plane/types";
import { CyclesOutline, IntakeOutline, ModuleOutline, PagesOutline, ViewsOutline } from "@makeplane/propel/icons";
// components
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useProject } from "@/hooks/store/use-project";
// plane web imports
import { UpgradeBadge } from "@/components/workspace/upgrade-badge";
// local imports
import { ProjectFeatureToggle } from "./helper";

type Props = {
  workspaceSlug: string;
  projectId: string;
  isAdmin: boolean;
};

const PROJECT_FEATURES_LIST = {
  cycles: {
    key: "cycles",
    property: "cycle_view",
    title: "Ciclos",
    description:
      "Organizá el trabajo en períodos de tiempo según lo que necesite cada proyecto y cambiá la frecuencia entre un período y otro.",
    icon: <CyclesOutline className="h-5 w-5 flex-shrink-0 rotate-180 text-tertiary" />,
    isPro: false,
    isEnabled: true,
  },
  modules: {
    key: "modules",
    property: "module_view",
    title: "Módulos",
    description: "Agrupá el trabajo en estructuras parecidas a subproyectos, con sus propios responsables y asignados.",
    icon: <ModuleOutline width={20} height={20} className="flex-shrink-0 text-tertiary" />,
    isPro: false,
    isEnabled: true,
  },
  views: {
    key: "views",
    property: "issue_views_view",
    title: "Vistas",
    description: "Guardá órdenes, filtros y opciones de visualización para después o compartilos.",
    icon: <ViewsOutline className="h-5 w-5 flex-shrink-0 text-tertiary" />,
    isPro: false,
    isEnabled: true,
  },
  pages: {
    key: "pages",
    property: "page_view",
    title: "Páginas",
    description: "Escribí lo que quieras, como en cualquier documento.",
    icon: <PagesOutline className="h-5 w-5 flex-shrink-0 text-tertiary" />,
    isPro: false,
    isEnabled: true,
  },
  inbox: {
    key: "intake",
    property: "inbox_view",
    title: "Recepción",
    description: "Evaluá y discutí los tickets antes de sumarlos al proyecto.",
    icon: <IntakeOutline className="h-5 w-5 flex-shrink-0 text-tertiary" />,
    isPro: false,
    isEnabled: true,
  },
};

export const ProjectFeaturesList = observer(function ProjectFeaturesList(props: Props) {
  const { workspaceSlug, projectId, isAdmin } = props;
  // store hooks
  const { t } = useTranslation();
  const { getProjectById, updateProject } = useProject();
  // derived values
  const currentProjectDetails = getProjectById(projectId);

  const handleSubmit = (_featureKey: string, featureProperty: string) => {
    if (!workspaceSlug || !projectId || !currentProjectDetails) return;

    // making the request to update the project feature
    const settingsPayload = {
      [featureProperty]: !currentProjectDetails?.[featureProperty as keyof IProject],
    };
    const updateProjectPromise = updateProject(workspaceSlug, projectId, settingsPayload);

    setPromiseToast(updateProjectPromise, {
      loading: "Actualizando la función del proyecto...",
      success: {
        title: "Listo",
        message: () => "Función del proyecto actualizada correctamente.",
      },
      error: {
        title: "Error",
        message: () => "Algo salió mal al actualizar la función del proyecto. Probá de nuevo.",
      },
    });
  };

  return (
    <section className="flex flex-col gap-y-4">
      <SettingsHeading
        title={t("projects_and_issues")}
        description={t("projects_and_issues_description")}
        variant="h5"
      />
      {Object.entries(PROJECT_FEATURES_LIST).map(([featureItemKey, featureItem]) => (
        <SettingsBoxedControlItem
          key={featureItemKey}
          title={
            <span>
              {t("common.actions.enable")} <span className="lowercase">{t(featureItem.key)}</span>
            </span>
          }
          titleAccessory={
            featureItem.isPro ? (
              <Tooltip label="Función Pro">
                <UpgradeBadge className="rounded-sm" />
              </Tooltip>
            ) : undefined
          }
          description={t(`${featureItem.key}_description`)}
          control={
            <ProjectFeatureToggle
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              featureItem={featureItem}
              value={Boolean(currentProjectDetails?.[featureItem.property as keyof IProject])}
              handleSubmit={handleSubmit}
              disabled={!isAdmin}
            />
          }
        />
      ))}
    </section>
  );
});
