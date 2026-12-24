/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
import { CyclesOutline, ModuleOutline, PagesOutline, ViewsOutline, WorkItemsOutline } from "@makeplane/propel/icons";
import type { ISvgIcons } from "@plane/blocks/icons";
// types
import type { TTourSteps } from "./root";

const sidebarOptions: {
  key: TTourSteps;
  labelKey: string;
  Icon: React.FC<ISvgIcons>;
}[] = [
  {
    key: "work-items",
    labelKey: "onboarding.tour.work_items.label",
    Icon: WorkItemsOutline,
  },
  {
    key: "cycles",
    labelKey: "onboarding.tour.cycles.label",
    Icon: CyclesOutline,
  },
  {
    key: "modules",
    labelKey: "onboarding.tour.modules.label",
    Icon: ModuleOutline,
  },
  {
    key: "views",
    labelKey: "onboarding.tour.views.label",
    Icon: ViewsOutline,
  },
  {
    key: "pages",
    labelKey: "onboarding.tour.pages.label",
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
    <div className="col-span-3 hidden bg-surface-2 p-8 lg:block">
      <h3 className="text-h6-medium">
        {t("onboarding.tour.sidebar_title")}
        <br />
        {t("onboarding.tour.sidebar_subtitle")}
      </h3>
      <div className="mt-8 space-y-5">
        {sidebarOptions.map((option) => (
          // oxlint-disable-next-line jsx_a11y/click-events-have-key-events
          <h5
            key={option.key}
            className={`flex cursor-pointer items-center gap-2 border-s-[3px] py-0.5 ps-3 pe-2 text-body-xs-medium capitalize ${
              step === option.key ? "border-accent-strong text-accent-primary" : "border-transparent text-secondary"
            }`}
            onClick={() => setStep(option.key)}
            // oxlint-disable-next-line jsx_a11y/prefer-tag-over-role
            role="button"
          >
            <option.Icon className="h-4 w-4" aria-hidden="true" />
            {t(option.labelKey)}
          </h5>
        ))}
      </div>
    </div>
  );
}
