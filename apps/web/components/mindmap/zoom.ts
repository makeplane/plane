/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export const MIN_SCALE = 0.3;
export const MAX_SCALE = 2;

export const clampScale = (scale: number): number => Math.min(MAX_SCALE, Math.max(MIN_SCALE, scale));

/** New scale after a wheel tick: scroll up zooms in, scroll down zooms out, always clamped. */
export const wheelScale = (scale: number, deltaY: number): number => clampScale(scale * (deltaY < 0 ? 1.1 : 1 / 1.1));
