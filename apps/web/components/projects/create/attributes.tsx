/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Controller, useFormContext } from "react-hook-form";
import { useParams } from "next/navigation";
// plane imports
import { Select } from "@plane/blocks/select";
import type { TNetworkChoice } from "@plane/constants";
import { NETWORK_CHOICES, ETabIndices } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { IProject } from "@plane/types";
import { getTabIndex } from "@plane/utils";
// components
import { MemberSelect } from "@/components/dropdowns/member/member-select";
import { TimezoneSelect } from "@/components/global";
import { CurrencySelectField } from "@/components/project/currency/select-field";
import { ProjectNetworkIcon } from "@/components/project/project-network-icon";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useWorkspaceFeatureFlag } from "@/hooks/use-workspace-feature-flag";

type Props = {
  isMobile?: boolean;
};

function ProjectAttributes(props: Props) {
  const { isMobile = false } = props;
  const { t } = useTranslation();
  const { control } = useFormContext<IProject>();
  const { getIndex } = getTabIndex(ETabIndices.PROJECT_CREATE, isMobile);
  const { workspaceSlug } = useParams();
  // left unset in the form, the server gives a new project this timezone itself
  const { currentWorkspace } = useWorkspace();
  const isCurrencyEnabled = useWorkspaceFeatureFlag(workspaceSlug?.toString())("project_currency");
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap gap-3">
        <div className="min-w-0 flex-1 basis-72 [&_[role=combobox]]:min-w-0">
          <Controller
            name="timezone"
            control={control}
            render={({ field: { value, onChange } }) => (
              <TimezoneSelect
                fieldLabel={t("common.project_timezone")}
                label={t("common.project_timezone")}
                value={value ?? currentWorkspace?.timezone ?? "UTC"}
                onChange={onChange}
              />
            )}
          />
        </div>
        {isCurrencyEnabled && (
          <Controller
            name="currency"
            control={control}
            render={({ field: { value, onChange } }) => (
              // propel sizes the field to its content, so it is stretched to the column here
              <div className="min-w-0 flex-1 basis-72 *:w-full [&_[role=combobox]]:w-full [&_[role=combobox]]:min-w-0">
                <CurrencySelectField value={value ?? "IRR"} onChange={onChange} />
              </div>
            )}
          />
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Controller
          name="network"
          control={control}
          render={({ field: { onChange, value } }) => {
            const currentNetwork = NETWORK_CHOICES.find((n) => n.key === value);

            return (
              <Select<TNetworkChoice>
                getValues={() => NETWORK_CHOICES}
                value={currentNetwork ?? null}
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
                estimateItemSize={64}
              >
                <Select.Trigger<TNetworkChoice>
                  variant="pill-md"
                  tabIndex={getIndex("network")}
                  prependIcon={(networks) =>
                    networks[0] ? <ProjectNetworkIcon iconKey={networks[0].iconKey} /> : undefined
                  }
                >
                  {(networks) => (
                    <span className="truncate">{networks[0] ? t(networks[0].i18n_label) : t("select_network")}</span>
                  )}
                </Select.Trigger>
              </Select>
            );
          }}
        />
        <Controller
          name="project_lead"
          control={control}
          render={({ field: { value, onChange } }) => {
            if (value === undefined || value === null || typeof value === "string")
              return (
                <MemberSelect
                  value={value ?? null}
                  // Re-picking the current lead (or clearing it) unsets it, as the legacy picker did.
                  onChange={(lead) => onChange(!lead || lead === value ? null : lead)}
                  placeholder={t("lead")}
                  multiple={false}
                  variant="pill-md"
                  tabIndex={getIndex("lead")}
                />
              );
            else return <></>;
          }}
        />
      </div>
    </div>
  );
}

export default ProjectAttributes;

export { ProjectAttributes };
