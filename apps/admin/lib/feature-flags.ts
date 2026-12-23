/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TFeatureFlag, TPlanFeatureFlagGrantInput } from "@plane/types";

type TDefault = Pick<TFeatureFlag, "is_active">;

/** Whether every workspace has the feature unless its plan says otherwise; stored as `is_active` false. */
export const isOnByDefault = (flag: TDefault) => !flag.is_active;

/** What a plan gives: its own answer when it has one, otherwise the system default. */
export const planFlagState = (flag: TDefault, grant: Pick<TPlanFeatureFlagGrantInput, "is_enabled"> | undefined) =>
  grant?.is_enabled === undefined
    ? { enabled: isOnByDefault(flag), fromDefault: true }
    : { enabled: grant.is_enabled, fromDefault: false };
