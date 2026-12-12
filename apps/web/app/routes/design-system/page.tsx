/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { Link } from "react-router";
// propel
import { Button } from "@makeplane/propel/components/button";
// local
import { useDesignSystemTemplate } from "./use-template";
import { TemplateSwitcher } from "./template-switcher";
import { ActionsGroup } from "./sections/actions";
import { BlocksSelectorsGroup } from "./sections/blocks-selectors";
import { DataGroup } from "./sections/data";
import { ElementsGroup } from "./sections/elements";
import { FeedbackGroup } from "./sections/feedback";
import { FormsGroup } from "./sections/forms";
import { IconsGroup } from "./sections/icons";
import { MenusGroup } from "./sections/menus";
import { NavigationGroup } from "./sections/navigation";
import { OverlaysGroup } from "./sections/overlays";
import { WebSharedGroup } from "./sections/web-shared";

type ThemeMode = "light" | "dark";

const CATEGORIES = [
  { id: "actions", label: "Actions" },
  { id: "forms", label: "Inputs & forms" },
  { id: "feedback", label: "Feedback" },
  { id: "overlays", label: "Overlays & menus" },
  { id: "menus", label: "Menus" },
  { id: "navigation", label: "Navigation & layout" },
  { id: "data", label: "Data & charts" },
  { id: "selectors", label: "Property selects" },
  { id: "elements", label: "Elements & widgets" },
  { id: "icons", label: "Icons & brand" },
  { id: "web-shared", label: "App shared" },
];

/**
 * Design System: every component Plane renders, each with live examples. The page sets the
 * theme on the document root while it is open, because propel's tokens are keyed off
 * `[data-theme]` and popovers and dialogs portal out of any local wrapper.
 */
export default function DesignSystemPage() {
  const [theme, setTheme] = useState<ThemeMode>("light");
  const [template, setTemplate] = useDesignSystemTemplate();

  useEffect(() => {
    const root = document.documentElement;
    const previousTheme = root.getAttribute("data-theme");
    const previousScheme = root.style.colorScheme;
    root.setAttribute("data-theme", theme);
    root.style.colorScheme = theme;
    return () => {
      if (previousTheme === null) root.removeAttribute("data-theme");
      else root.setAttribute("data-theme", previousTheme);
      root.style.colorScheme = previousScheme;
    };
  }, [theme]);

  return (
    <div className="min-h-screen bg-canvas text-primary">
      <header className="sticky top-0 z-10 flex flex-col gap-3 border-b border-subtle bg-canvas/95 px-6 py-4 backdrop-blur">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-col">
            <h1 className="text-20 font-semibold text-primary">Design System</h1>
            <p className="text-12 text-tertiary">
              Live examples of every Projia component: propel primitives, @plane/blocks composites and app-shared
              pieces.{" "}
              <Link to="/design-system/playground" className="underline hover:text-primary">
                Open the playground
              </Link>
            </p>
          </div>
          <div className="flex items-center gap-2">
            <TemplateSwitcher value={template} onChange={setTemplate} />
            <div className="flex items-center gap-2" role="group" aria-label="Theme">
              <Button
                stretch="auto"
                label="Light"
                variant={theme === "light" ? "primary" : "secondary"}
                size="sm"
                aria-pressed={theme === "light"}
                onClick={() => setTheme("light")}
              />
              <Button
                stretch="auto"
                label="Dark"
                variant={theme === "dark" ? "primary" : "secondary"}
                size="sm"
                aria-pressed={theme === "dark"}
                onClick={() => setTheme("dark")}
              />
            </div>
          </div>
        </div>
        <nav aria-label="Design system categories" className="flex flex-wrap gap-2">
          {CATEGORIES.map((category) => (
            <a
              key={category.id}
              href={`#${category.id}`}
              className="rounded-md border border-subtle px-2.5 py-1 text-12 text-secondary hover:bg-layer-1-hover hover:text-primary"
            >
              {category.label}
            </a>
          ))}
        </nav>
      </header>

      <main className="mx-auto flex max-w-[1400px] flex-col gap-16 px-6 py-10">
        <ActionsGroup />
        <FormsGroup />
        <FeedbackGroup />
        <OverlaysGroup />
        <MenusGroup template={template} />
        <NavigationGroup />
        <DataGroup />
        <BlocksSelectorsGroup />
        <ElementsGroup />
        <IconsGroup template={template} />
        <WebSharedGroup />
      </main>
    </div>
  );
}
