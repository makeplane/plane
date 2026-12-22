/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { IconGlyph } from "@makeplane/propel/components/icon";
import type { TAdminMessageKey } from "@/i18n/admin-messages";

export type TSidebarMenuItem = {
  Icon: IconGlyph;
  nameKey: TAdminMessageKey;
  /** Shown as the row's tooltip; the sidebar renders names only. */
  descriptionKey: TAdminMessageKey;
  href: string;
};
