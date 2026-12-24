/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { CyclesOutline, ModuleOutline, PagesOutline, ViewsOutline, WorkItemsOutline } from "@makeplane/propel/icons";
import type { ISvgIcons } from "@plane/blocks/icons";
import type { TTranslationKeys } from "@plane/i18n";
import { useTranslation } from "@plane/i18n";
// types
import type { TTourSteps } from "./root";

const sidebarOptions: {
  key: TTourSteps;
  labelKey: TTranslationKeys;
  Icon: React.FC<ISvgIcons>;
}[] = [
  {
    key: "work-items",
    labelKey: "work_items",
    Icon: WorkItemsOutline,
  },
  {
    key: "cycles",
    labelKey: "project_settings.features.cycles.short_title",
    Icon: CyclesOutline,
  },
  {
    key: "modules",
    labelKey: "modules",
    Icon: ModuleOutline,
  },
  {
    key: "views",
    labelKey: "views",
    Icon: ViewsOutline,
  },
  {
    key: "pages",
    labelKey: "project_settings.features.pages.short_title",
    Icon: PagesOutline,
  },
];

type Props = {
  step: TTourSteps;
  setStep: React.Dispatch<React.SetStateAction<TTourSteps>>;
};

export function TourSidebar({ step, setStep }: Props) {
  const { t } = useTranslation();

  return (
    <div className="col-span-3 hidden overflow-y-auto bg-surface-2 px-4 py-8 wrap-anywhere lg:block xl:px-6 2xl:px-8">
      <h3 className="text-h6-medium">
        {t("home.tour.sidebar_title")}
        <br />
        {t("home.tour.sidebar_subtitle")}
      </h3>
      <div className="mt-8 space-y-5">
        {sidebarOptions.map((option) => (
          <button
            type="button"
            key={option.key}
            className={`flex w-full cursor-pointer items-center gap-2 border-l-[3px] py-0.5 pl-3 text-left text-body-xs-medium ${
              step === option.key ? "border-accent-strong text-accent-primary" : "border-transparent text-secondary"
            }`}
            onClick={() => setStep(option.key)}
            aria-current={step === option.key ? "step" : undefined}
          >
            <option.Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            {t(option.labelKey)}
          </button>
        ))}
      </div>
    </div>
  );
}
