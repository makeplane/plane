/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TCoreLoginMediums } from "@plane/types";

// Plain strings are product names, which are never translated.
export type TLoginMediumLabel = string | { i18n_label: string };

export const CORE_LOGIN_MEDIUM_LABELS: Record<TCoreLoginMediums, TLoginMediumLabel> = {
  email: { i18n_label: "email" },
  "magic-code": { i18n_label: "auth.common.magic_code.label" },
  github: "GitHub",
  gitlab: "GitLab",
  google: "Google",
  gitea: "Gitea",
};
