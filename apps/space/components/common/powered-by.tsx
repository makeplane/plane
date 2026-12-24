/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { SOURCE_CODE_URL } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// assets
import { PlaneLogo } from "@plane/blocks/icons";

type TPoweredBy = {
  disabled?: boolean;
};

export function PoweredBy(props: TPoweredBy) {
  // props
  const { disabled = false } = props;
  const { t } = useTranslation();

  if (disabled) return null;

  return (
    <a
      href={SOURCE_CODE_URL}
      className="fixed right-5 bottom-2.5 !z-[999999] flex items-center gap-1 rounded-sm border border-subtle bg-layer-3 px-2 py-1 shadow-raised-100"
      target="_blank"
      rel="noreferrer noopener"
    >
      <PlaneLogo className="h-3 w-auto text-primary" />
      <div className="text-caption-sm-regular">
        {t("auth_flow.space.powered_by")} <span className="font-semibold">Projia Publish</span> ·{" "}
        {t("auth_flow.space.source_code")}
      </div>
    </a>
  );
}
