/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { applyPlatformTemplate, getStoredPlatformTemplate } from "@/helpers/platform-template";

/** Applies the saved platform template to the document root on every load. Renders nothing. */
export function PlatformTemplateSync() {
  useEffect(() => {
    applyPlatformTemplate(getStoredPlatformTemplate());
  }, []);
  return null;
}
