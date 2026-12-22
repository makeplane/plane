/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
// helpers
import { cn } from "@plane/utils";
// hooks
import { useInstanceVersionLabel } from "@/hooks/use-instance-version";

export const ProductUpdatesHeader = observer(function ProductUpdatesHeader() {
  const { t } = useTranslation();
  const versionLabel = useInstanceVersionLabel();
  return (
    <div className="mx-6 my-4 flex flex-shrink-0 items-center justify-between gap-2">
      <div className="flex w-full items-center">
        <div className="flex gap-2 text-h5-medium">{t("whats_new")}</div>
        {versionLabel && (
          <div
            className={cn(
              "mx-2 rounded-full bg-accent-primary/20 px-2 py-0.5 text-center text-caption-sm-medium text-accent-primary"
            )}
          >
            {versionLabel}
          </div>
        )}
      </div>
    </div>
  );
});
