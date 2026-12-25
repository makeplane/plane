/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { AIQuotaService } from "@plane/services";
import type { TAIQuotaWindow } from "@plane/types";

export const aiQuotaService = new AIQuotaService();

export const AI_WINDOWS: TAIQuotaWindow[] = ["5h", "daily", "weekly"];
