/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { CloseOutline } from "@makeplane/propel/icons";
import { PlaneLockup } from "@plane/blocks/icons";
import type { TTranslationKeys } from "@plane/i18n";
import { useTranslation } from "@plane/i18n";
// assets
import CyclesTour from "@/app/assets/onboarding/cycles.webp?url";
import IssuesTour from "@/app/assets/onboarding/issues.webp?url";
import ModulesTour from "@/app/assets/onboarding/modules.webp?url";
import PagesTour from "@/app/assets/onboarding/pages.webp?url";
import ViewsTour from "@/app/assets/onboarding/views.webp?url";
// hooks
import { useCommandPalette } from "@/hooks/store/use-command-palette";
import { useUser } from "@/hooks/store/user";
// local imports
import { TourSidebar } from "./sidebar";

export type TOnboardingTourProps = {
  onComplete: () => void;
};

export type TTourSteps = "welcome" | "work-items" | "cycles" | "modules" | "views" | "pages";

const TOUR_STEPS: {
  key: TTourSteps;
  titleKey: TTranslationKeys;
  descriptionKey: TTranslationKeys;
  image: string;
  prevStep?: TTourSteps;
  nextStep?: TTourSteps;
}[] = [
  {
    key: "work-items",
    titleKey: "home.tour.work_items.title",
    descriptionKey: "home.tour.work_items.description",
    image: IssuesTour,
    nextStep: "cycles",
  },
  {
    key: "cycles",
    titleKey: "home.tour.cycles.title",
    descriptionKey: "home.tour.cycles.description",
    image: CyclesTour,
    prevStep: "work-items",
    nextStep: "modules",
  },
  {
    key: "modules",
    titleKey: "home.tour.modules.title",
    descriptionKey: "home.tour.modules.description",
    image: ModulesTour,
    prevStep: "cycles",
    nextStep: "views",
  },
  {
    key: "views",
    titleKey: "views",
    descriptionKey: "home.tour.views.description",
    image: ViewsTour,
    prevStep: "modules",
    nextStep: "pages",
  },
  {
    key: "pages",
    titleKey: "home.tour.pages.title",
    descriptionKey: "home.tour.pages.description",
    image: PagesTour,
    prevStep: "views",
  },
];

export const TourRoot = observer(function TourRoot(props: TOnboardingTourProps) {
  const { onComplete } = props;
  const { t } = useTranslation();
  // states
  const [step, setStep] = useState<TTourSteps>("welcome");
  // store hooks
  const { toggleCreateProjectModal } = useCommandPalette();
  const { data: currentUser } = useUser();

  const name = [currentUser?.first_name, currentUser?.last_name].join(" ").trim();
  const currentStepIndex = TOUR_STEPS.findIndex((tourStep) => tourStep.key === step);
  const currentStep = TOUR_STEPS[currentStepIndex];
  const title = currentStep && t(currentStep.titleKey);

  return (
    <>
      {step === "welcome" ? (
        <div className="w-4/5 overflow-hidden rounded-[10px] bg-surface-1 md:w-1/2 lg:w-2/5">
          <div className="h-full overflow-hidden">
            <div className="grid h-64 place-items-center bg-accent-primary">
              <PlaneLockup className="h-10 w-auto text-on-color" />
            </div>
            <div className="flex flex-col overflow-y-auto p-6">
              <h3 className="font-semibold wrap-anywhere sm:text-h5-regular">
                {name ? t("home.tour.welcome_with_name", { name }) : t("home.tour.welcome")}
              </h3>
              <p className="mt-3 text-body-xs-regular text-secondary">{t("home.tour.intro")}</p>
              <div className="flex h-full items-end">
                <div className="mt-12 flex flex-wrap items-center gap-x-6 gap-y-3">
                  <Button
                    variant="primary"
                    size="sm"
                    stretch="auto"
                    label={t("home.tour.start")}
                    onClick={() => {
                      setStep("work-items");
                    }}
                  />
                  <button
                    type="button"
                    className="bg-transparent text-caption-sm-medium text-accent-primary outline-subtle-1"
                    onClick={() => {
                      onComplete();
                    }}
                  >
                    {t("home.tour.skip")}
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="relative grid h-3/5 w-4/5 grid-cols-10 overflow-hidden rounded-[10px] bg-surface-1 sm:h-3/4 md:w-1/2 lg:w-3/5">
          <button
            type="button"
            aria-label={t("close")}
            className="fixed top-[19%] right-[9%] z-10 translate-x-1/2 -translate-y-1/2 cursor-pointer rounded-full border border-strong bg-surface-1 p-1 sm:top-[11.5%] md:right-[24%] lg:right-[19%]"
            onClick={onComplete}
          >
            <CloseOutline className="border-strong- h-3 w-3 text-primary" />
          </button>
          <TourSidebar step={step} setStep={setStep} />
          <div className="col-span-10 flex h-full flex-col overflow-hidden lg:col-span-7">
            <div
              className={`flex min-h-1/4 flex-1 items-end overflow-hidden bg-accent-primary ${
                currentStepIndex % 2 === 0 ? "justify-end" : "justify-start"
              }`}
            >
              <img src={currentStep.image} className="h-full w-full object-cover" alt={title} />
            </div>
            <div className="flex min-h-1/2 flex-col overflow-y-auto p-4 sm:min-h-2/5">
              <h3 className="font-semibold sm:text-h5-regular">{title}</h3>
              <p className="mt-3 text-body-xs-regular text-secondary">{t(currentStep.descriptionKey)}</p>
              <div className="mt-3 flex grow flex-wrap items-end justify-between gap-4">
                <div className="flex items-center gap-4">
                  {currentStep.prevStep && (
                    <Button
                      variant="secondary"
                      size="sm"
                      stretch="auto"
                      label={t("common.go_back")}
                      onClick={() => setStep(currentStep.prevStep ?? "welcome")}
                    />
                  )}
                  {currentStep.nextStep && (
                    <Button
                      variant="primary"
                      size="sm"
                      stretch="auto"
                      label={t("next")}
                      onClick={() => setStep(currentStep.nextStep ?? "work-items")}
                    />
                  )}
                </div>
                {currentStepIndex === TOUR_STEPS.length - 1 && (
                  <Button
                    variant="primary"
                    size="sm"
                    stretch="auto"
                    label={t("home.tour.create_project")}
                    onClick={() => {
                      onComplete();
                      toggleCreateProjectModal(true);
                    }}
                  />
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
});
