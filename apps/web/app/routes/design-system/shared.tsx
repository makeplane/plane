/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Component, createContext, useContext } from "react";
import type { ReactNode } from "react";

/**
 * When set, only the card whose name matches is rendered, and the group headings are hidden. The
 * playground uses this to show one component at a time from the reference examples.
 */
export const DSFocusContext = createContext<string | null>(null);

type DSGroupProps = {
  id: string;
  title: string;
  description: string;
  children: ReactNode;
};

/** A category of the design system. Its children are the component cards of that category. */
export function DSGroup({ id, title, description, children }: DSGroupProps) {
  const focus = useContext(DSFocusContext);
  if (focus !== null) {
    return (
      <section id={id} className="flex flex-col gap-6">
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">{children}</div>
      </section>
    );
  }
  return (
    <section id={id} className="flex scroll-mt-6 flex-col gap-6">
      <div className="flex flex-col gap-1 border-b border-subtle pb-3">
        <h2 className="text-18 font-semibold text-primary">{title}</h2>
        <p className="max-w-3xl text-13 text-secondary">{description}</p>
      </div>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">{children}</div>
    </section>
  );
}

type DSComponentProps = {
  name: string;
  importPath: string;
  description: string;
  /** Spans both columns on wide screens; use for tables, charts and other wide surfaces. */
  wide?: boolean;
  children: ReactNode;
};

type DSErrorBoundaryProps = {
  name: string;
  children: ReactNode;
};

type DSErrorBoundaryState = {
  error: Error | null;
};

/**
 * Keeps one failing example from blanking the whole page: the error is shown in place of that
 * component's examples and the rest of the page keeps rendering.
 */
class DSErrorBoundary extends Component<DSErrorBoundaryProps, DSErrorBoundaryState> {
  state: DSErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): DSErrorBoundaryState {
    return { error };
  }

  render() {
    const { error } = this.state;
    if (error) {
      return (
        <p role="alert" data-ds-error={this.props.name} className="text-13 text-secondary">
          Failed to render {this.props.name}: {error.message}
        </p>
      );
    }
    return this.props.children;
  }
}

/** One component: its name, import path, a one-line summary and its live examples. */
export function DSComponent({ name, importPath, description, wide = false, children }: DSComponentProps) {
  const focus = useContext(DSFocusContext);
  if (focus !== null && focus !== name) return null;
  return (
    <article
      data-ds-component={name}
      className={`flex min-w-0 flex-col gap-4 rounded-xl border border-subtle bg-layer-1 p-5 ${wide ? "xl:col-span-2" : ""}`}
    >
      <header className="flex flex-col gap-1">
        <h3 className="text-14 font-semibold text-primary">{name}</h3>
        <code className="text-11 break-all text-tertiary">{importPath}</code>
        <p className="text-12 text-secondary">{description}</p>
      </header>
      <div className="flex flex-col gap-5">
        <DSErrorBoundary name={name}>{children}</DSErrorBoundary>
      </div>
    </article>
  );
}

type DSVariantProps = {
  label: string;
  children: ReactNode;
};

/** A labelled row of variants, sizes or states of one component. */
export function DSVariant({ label, children }: DSVariantProps) {
  return (
    <div className="flex flex-col gap-2">
      <span className="text-11 font-medium tracking-wide text-tertiary uppercase">{label}</span>
      <div className="flex min-w-0 flex-wrap items-center gap-3">{children}</div>
    </div>
  );
}
