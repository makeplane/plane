/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useSyncExternalStore } from "react";
import { PLATFORM_TEMPLATE } from "@/helpers/platform-template";

const TEMPLATE_ATTRIBUTE = "data-ds-template";

function subscribe(onChange: () => void) {
  if (typeof document === "undefined") return () => {};
  // The template lives on the document root (see helpers/platform-template.ts), so watch that attribute.
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: [TEMPLATE_ATTRIBUTE] });
  return () => observer.disconnect();
}

const getSnapshot = () => document.documentElement.getAttribute(TEMPLATE_ATTRIBUTE) ?? PLATFORM_TEMPLATE;
const getServerSnapshot = () => PLATFORM_TEMPLATE;

/**
 * The UI kit template active on the document root: "modern", unless the design-system page switches it.
 * Re-renders when it changes,
 * so layout pieces can adapt without a reload.
 */
export function usePlatformTemplate(): string {
  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
}
