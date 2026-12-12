/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { SOURCE_CODE_URL } from "@plane/constants";
import { useTranslation } from "@plane/i18n";

export function SourceCodeLink() {
  const { t } = useTranslation();
  return (
    <a
      href={SOURCE_CODE_URL}
      target="_blank"
      rel="noopener noreferrer"
      className="text-body-xs-regular text-tertiary underline-offset-2 hover:text-primary hover:underline"
    >
      {t("source_code")}
    </a>
  );
}
