/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
// propel
import { Button } from "@makeplane/propel/components/button";
// local
import { ActionsGroup } from "../sections/actions";
import { BlocksSelectorsGroup } from "../sections/blocks-selectors";
import { DataGroup } from "../sections/data";
import { ElementsGroup } from "../sections/elements";
import { FeedbackGroup } from "../sections/feedback";
import { FormsGroup } from "../sections/forms";
import { IconsGroup } from "../sections/icons";
import { NavigationGroup } from "../sections/navigation";
import { OverlaysGroup } from "../sections/overlays";
import { MenusGroup } from "../sections/menus";
import { WebSharedGroup } from "../sections/web-shared";
import { DSFocusContext } from "../shared";
import { TemplateSwitcher } from "../template-switcher";
import type { TDesignSystemTemplateId } from "@/helpers/design-system-templates";
import { useDesignSystemTemplate } from "../use-template";
import { COMPONENT_NAMES } from "./component-names";
import type { ControlDef, ControlValue, ControlValues, PlaygroundEntry, SampleLocale } from "./registry";
import { controlDefault, PLAYGROUND_ENTRIES, SAMPLE_LOCALES, SAMPLE_TEXT } from "./registry";

type ThemeMode = "light" | "dark";

/** The starting values of an entry's controls in the given sample language. */
function defaultValues(entry: PlaygroundEntry, locale: SampleLocale): ControlValues {
  return Object.fromEntries(entry.controls.map((control) => [control.key, controlDefault(control, locale)]));
}

/** The starting values of every entry in the given sample language. */
function allDefaultValues(locale: SampleLocale): Record<string, ControlValues> {
  return Object.fromEntries(PLAYGROUND_ENTRIES.map((item) => [item.id, defaultValues(item, locale)]));
}

const CONTROL_INPUT_CLASS =
  "rounded-md border border-subtle bg-surface-1 px-2 py-1 text-13 text-primary focus:outline-none focus:ring-1 focus:ring-accent-strong";

type ControlFieldProps = {
  control: ControlDef;
  value: ControlValue;
  onChange: (value: ControlValue) => void;
};

/** One control in the side panel. The input type follows the control's declared type. */
function ControlField({ control, value, onChange }: ControlFieldProps) {
  const id = `playground-control-${control.key}`;
  const label = control.label;

  if (control.type === "boolean") {
    return (
      <div className="flex items-center justify-between gap-3">
        <label htmlFor={id} className="text-13 text-secondary">
          {label}
        </label>
        <input id={id} type="checkbox" checked={value === true} onChange={(event) => onChange(event.target.checked)} />
      </div>
    );
  }

  if (control.type === "select") {
    return (
      <div className="flex items-center justify-between gap-3">
        <label htmlFor={id} className="text-13 text-secondary">
          {label}
        </label>
        <select
          id={id}
          className={CONTROL_INPUT_CLASS}
          value={String(value)}
          onChange={(event) => onChange(event.target.value)}
        >
          {control.options.map((option) => (
            <option key={option} value={option}>
              {option}
            </option>
          ))}
        </select>
      </div>
    );
  }

  if (control.type === "number") {
    return (
      <div className="flex flex-col gap-1">
        <div className="flex items-center justify-between gap-3">
          <label htmlFor={id} className="text-13 text-secondary">
            {label}
          </label>
          <span className="text-12 text-tertiary tabular-nums">{String(value)}</span>
        </div>
        <input
          id={id}
          type="range"
          min={control.min}
          max={control.max}
          value={Number(value)}
          onChange={(event) => onChange(Number(event.target.value))}
        />
      </div>
    );
  }

  return (
    <div className="flex items-center justify-between gap-3">
      <label htmlFor={id} className="text-13 text-secondary">
        {label}
      </label>
      <input
        id={id}
        type="text"
        className={CONTROL_INPUT_CLASS}
        value={String(value)}
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  );
}

/**
 * The reference examples for one component: the same groups as the design-system page, with every
 * card except the selected one hidden.
 */
function ReferenceExamples({ name, template }: { name: string; template: TDesignSystemTemplateId }) {
  return (
    <DSFocusContext.Provider value={name}>
      <div data-ds-playground-focus={name} className="flex flex-col gap-10">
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
      </div>
    </DSFocusContext.Provider>
  );
}

/**
 * Playground: every component on the design-system page is listed on the left. Components with
 * controls are driven interactively in the middle, with their props on the right. The rest show
 * their live reference examples. The page itself stays in English; the header's sample language
 * only changes the sample text inside the components.
 */
export default function DesignSystemPlaygroundPage() {
  const [theme, setTheme] = useState<ThemeMode>("light");
  const [template, setTemplate] = useDesignSystemTemplate();
  const [sampleLocale, setSampleLocale] = useState<SampleLocale>("en");
  const [selectedName, setSelectedName] = useState<string>("Button");
  const [query, setQuery] = useState("");
  const [valuesById, setValuesById] = useState<Record<string, ControlValues>>(() => allDefaultValues("en"));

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

  const names = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return COMPONENT_NAMES.filter((name) => name.toLowerCase().includes(needle));
  }, [query]);

  const entry = PLAYGROUND_ENTRIES.find((item) => item.dsName === selectedName) ?? null;
  const values = entry ? valuesById[entry.id] : undefined;
  const sampleDirection = SAMPLE_LOCALES.find((item) => item.value === sampleLocale)?.dir ?? "ltr";

  /** Switching the sample language resets the controls to that language's sample text. */
  const changeSampleLocale = (next: SampleLocale) => {
    setSampleLocale(next);
    setValuesById(allDefaultValues(next));
  };

  const updateValue = (key: string, value: ControlValue) => {
    if (!entry) return;
    setValuesById((previous) => ({
      ...previous,
      [entry.id]: { ...previous[entry.id], [key]: value },
    }));
  };

  const resetValues = () => {
    if (!entry) return;
    setValuesById((previous) => ({ ...previous, [entry.id]: defaultValues(entry, sampleLocale) }));
  };

  return (
    <div className="flex min-h-screen flex-col bg-canvas text-primary">
      <header className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 border-b border-subtle bg-canvas/95 px-6 py-4 backdrop-blur">
        <div className="flex flex-col">
          <h1 className="text-20 font-semibold text-primary">Playground</h1>
          <p className="text-12 text-tertiary">
            Every component from the design system. Change a component&apos;s props with the controls, or read its live
            examples.{" "}
            <Link to="/design-system" className="underline hover:text-primary">
              Back to the design system
            </Link>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <TemplateSwitcher value={template} onChange={setTemplate} />
          <select
            aria-label="Sample language"
            value={sampleLocale}
            onChange={(event) => changeSampleLocale(event.target.value as SampleLocale)}
            className={CONTROL_INPUT_CLASS}
          >
            {SAMPLE_LOCALES.map((language) => (
              <option key={language.value} value={language.value}>
                {language.label}
              </option>
            ))}
          </select>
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
      </header>

      <div className="grid flex-1 grid-cols-1 gap-0 md:grid-cols-[240px_minmax(0,1fr)_280px]">
        <nav aria-label="Filter components" className="flex flex-col gap-2 border-r border-subtle p-4">
          <input
            type="search"
            aria-label="Filter components"
            placeholder="Filter components"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            className={CONTROL_INPUT_CLASS}
          />
          <div className="flex max-h-[calc(100vh-200px)] flex-col gap-0.5 overflow-y-auto">
            {names.map((name) => {
              const hasControls = PLAYGROUND_ENTRIES.some((item) => item.dsName === name);
              const isSelected = name === selectedName;
              return (
                <button
                  key={name}
                  type="button"
                  aria-current={isSelected ? "true" : undefined}
                  onClick={() => setSelectedName(name)}
                  className={`flex items-center justify-between gap-2 rounded-md px-2.5 py-1.5 text-left text-12 ${
                    isSelected
                      ? "bg-layer-1-selected font-medium text-primary"
                      : "text-secondary hover:bg-layer-1-hover"
                  }`}
                >
                  <span className="truncate">{name}</span>
                  {hasControls ? <span className="shrink-0 text-11 text-tertiary">controls</span> : null}
                </button>
              );
            })}
            {names.length === 0 ? <p className="px-2.5 py-2 text-12 text-tertiary">No component matches.</p> : null}
          </div>
        </nav>

        <main className="flex min-w-0 flex-col gap-4 p-6">
          {entry && values ? (
            <>
              <div className="flex flex-col gap-1">
                <h2 className="text-18 font-semibold text-primary">{entry.name}</h2>
                <code className="text-11 break-all text-tertiary">{entry.importPath}</code>
                <p className="text-12 text-secondary">{entry.description}</p>
              </div>
              <div
                data-ds-playground-stage={entry.id}
                dir={sampleDirection}
                className="flex min-h-[320px] flex-1 items-center justify-center rounded-xl border border-dashed border-subtle bg-layer-1 p-8"
              >
                <div className="flex max-w-full min-w-0 items-center justify-center">
                  {entry.render(values, SAMPLE_TEXT[sampleLocale])}
                </div>
              </div>
            </>
          ) : (
            <ReferenceExamples name={selectedName} template={template} />
          )}
        </main>

        <aside aria-label="Controls" className="flex flex-col gap-4 border-l border-subtle p-4">
          <div className="flex items-center justify-between">
            <h3 className="text-14 font-semibold text-primary">Controls</h3>
            {entry ? <Button stretch="auto" label="Reset" variant="ghost" size="sm" onClick={resetValues} /> : null}
          </div>
          {entry && values ? (
            entry.controls.map((control) => (
              <ControlField
                key={control.key}
                control={control}
                value={values[control.key]}
                onChange={(value) => updateValue(control.key, value)}
              />
            ))
          ) : (
            <p className="text-12 text-secondary">
              {selectedName} has no controls yet. Its live examples are shown in the middle.
            </p>
          )}
        </aside>
      </div>
    </div>
  );
}
