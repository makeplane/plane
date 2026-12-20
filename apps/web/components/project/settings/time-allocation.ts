/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/** Plan feature code of the time allocation of members on a project (registered by the billing migration). */
export const TIME_ALLOCATION_FLAG_CODE = "time_allocation";

/** The shares a project admin can pick, from 0% to 100% in steps of 10. */
export const TIME_ALLOCATION_OPTIONS: number[] = Array.from({ length: 11 }, (_, index) => index * 10);
