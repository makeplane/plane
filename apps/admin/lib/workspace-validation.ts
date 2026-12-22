/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TAdminMessageKey } from "@/i18n/admin-messages";

/** The shared validators (`@plane/utils`) answer in English; these are their rejections. */
const VALIDATION_KEYS: Record<string, TAdminMessageKey> = {
  "Workspace name is required": "space.name_required",
  "Workspace name must be 80 characters or less": "space.name_too_long",
  "Workspace name cannot contain special characters like < > ' \" { } [ ] * ^ ! # %": "space.name_special",
  "Workspace name can only contain letters, numbers, spaces, hyphens, and underscores": "space.name_charset",
  "Workspace name must contain at least one letter or number": "space.name_alphanumeric",
  "Slug is required": "space.slug_required",
  "Slug must be 48 characters or less": "space.slug_too_long",
  "Slug cannot contain special characters like < > ' \" { } [ ] * ^ ! # %": "space.slug_special",
  "Slug can only contain letters, numbers, hyphens, and underscores": "space.slug_charset",
};

/** Translates a validator result, keeping `true` and any message it does not know. */
export const translateValidation = (
  result: boolean | string,
  t: (key: TAdminMessageKey) => string
): boolean | string => {
  if (typeof result !== "string") return result;
  const key = VALIDATION_KEYS[result];
  return key ? t(key) : result;
};
