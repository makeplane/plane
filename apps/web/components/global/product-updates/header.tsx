/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
// local imports
import { NOVEDADES } from "./novedades";

export function ProductUpdatesHeader() {
  const { t } = useTranslation();
  const [year, month, day] = (NOVEDADES[0]?.date ?? "").split("-");
  return (
    <div className="mx-6 my-4 flex flex-shrink-0 items-center gap-2">
      <div className="text-h5-medium">{t("whats_new")}</div>
      {NOVEDADES[0] && (
        <div className="rounded-full bg-accent-primary/20 px-2 py-0.5 text-caption-sm-medium text-accent-primary">
          {day}/{month}/{year}
        </div>
      )}
    </div>
  );
}
