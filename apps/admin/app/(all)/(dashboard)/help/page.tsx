/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Link, useSearchParams } from "react-router";

import { useAdminLanguage } from "@/hooks/use-admin-language";
import { BillingRTLFrame, BillingSection } from "../billing/components/billing-layout";
import { HELP_TOPICS } from "./topics";

export default function HelpPage() {
  const { t, language } = useAdminLanguage();
  const [params] = useSearchParams();
  const column = language === "fa" ? 0 : 1;
  const topic = HELP_TOPICS.find((entry) => entry.id === params.get("topic")) ?? HELP_TOPICS[0];

  return (
    <BillingRTLFrame title={topic.title[column]} description={t("help.description")}>
      <div className="flex flex-wrap items-center gap-4">
        <Link to={topic.href} className="text-body-xs-medium text-accent-primary">
          {t("help.open_screen")}
        </Link>
        {HELP_TOPICS.length > 1 &&
          HELP_TOPICS.map((entry) => (
            <Link key={entry.id} to={`/help/?topic=${entry.id}`} className="text-body-xs-regular text-secondary">
              {entry.title[column]}
            </Link>
          ))}
      </div>
      {topic.sections.map((section) => (
        <BillingSection key={section.title[1]} title={section.title[column]}>
          {section.body.map((paragraph) => (
            <p key={paragraph[1]} className="text-body-sm-regular text-secondary">
              {paragraph[column]}
            </p>
          ))}
        </BillingSection>
      ))}
    </BillingRTLFrame>
  );
}
