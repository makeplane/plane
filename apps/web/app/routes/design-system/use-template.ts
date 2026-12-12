/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useState } from "react";
import {
  DEFAULT_DESIGN_SYSTEM_TEMPLATE,
  DESIGN_SYSTEM_TEMPLATE_STORAGE_KEY,
  isDesignSystemTemplateId,
} from "@/helpers/design-system-templates";
import type { TDesignSystemTemplateId } from "@/helpers/design-system-templates";

const readStoredTemplate = (): TDesignSystemTemplateId => {
  if (typeof window === "undefined") return DEFAULT_DESIGN_SYSTEM_TEMPLATE;
  const stored = window.localStorage.getItem(DESIGN_SYSTEM_TEMPLATE_STORAGE_KEY);
  return isDesignSystemTemplateId(stored) ? stored : DEFAULT_DESIGN_SYSTEM_TEMPLATE;
};

/**
 * Selects the UI kit template for a design-system page. The choice is stored, so the design system
 * and the playground show the same template. The template is applied to the document root while the
 * page is open, because propel tokens are read from the root and popovers portal out of local wrappers.
 */
export function useDesignSystemTemplate(): [TDesignSystemTemplateId, (next: TDesignSystemTemplateId) => void] {
  const [template, setTemplate] = useState<TDesignSystemTemplateId>(DEFAULT_DESIGN_SYSTEM_TEMPLATE);

  // Read the stored choice after mount, so the server and first client render agree.
  useEffect(() => {
    setTemplate(readStoredTemplate());
  }, []);

  useEffect(() => {
    const root = document.documentElement;
    const previous = root.getAttribute("data-ds-template");
    root.setAttribute("data-ds-template", template);
    return () => {
      if (previous === null) root.removeAttribute("data-ds-template");
      else root.setAttribute("data-ds-template", previous);
    };
  }, [template]);

  // Only a user choice is stored. Writing from the effect would overwrite the saved value on mount.
  const selectTemplate = useCallback((next: TDesignSystemTemplateId) => {
    window.localStorage.setItem(DESIGN_SYSTEM_TEMPLATE_STORAGE_KEY, next);
    setTemplate(next);
  }, []);

  return [template, selectTemplate];
}
