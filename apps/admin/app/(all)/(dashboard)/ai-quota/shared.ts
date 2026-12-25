/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { AIQuotaService } from "@plane/services";
import type { TAIQuotaWindow } from "@plane/types";

export const AI_QUOTA_KEY = "INSTANCE_AI_QUOTA";

export const aiQuotaService = new AIQuotaService();

export const AI_WINDOWS: TAIQuotaWindow[] = ["5h", "daily", "weekly"];

/** An empty box is null: no figure. */
export const toTokens = (value: string): number | null =>
  value.trim() === "" ? null : Math.max(0, Math.floor(Number(value)));
