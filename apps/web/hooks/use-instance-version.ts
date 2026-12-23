/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import { formatInstanceVersion } from "@plane/utils";
// hooks
import { useInstance } from "@/hooks/store/use-instance";

/** "Version: v1.5.3" for the running instance, or undefined when the backend has no APP_VERSION. Use inside an observer. */
export const useInstanceVersionLabel = (): string | undefined => {
  const { t } = useTranslation();
  const { instance } = useInstance();
  const version = instance?.current_version;
  return version ? `${t("version")}: ${formatInstanceVersion(version)}` : undefined;
};
