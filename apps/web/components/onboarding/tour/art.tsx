/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * The pictures of the product tour. The shipped screenshots show an English, left-to-right product,
 * so a Persian reader gets the same scenes drawn with translated text instead.
 */

import type { ReactNode } from "react";
import { CyclesOutline, ModuleOutline, PagesOutline, ViewsOutline, WorkItemsOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
import type { TTourSteps } from "./root";

type TTranslate = (key: string) => string;

const art = (t: TTranslate, key: string) => t(`onboarding.art.${key}`);

function Window({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <div className="flex h-full w-full flex-col overflow-hidden rounded-ss-lg border border-subtle bg-surface-1 shadow-raised-200">
      <div className="flex items-center gap-2 border-b border-subtle px-3 py-2 text-caption-sm-medium text-primary">
        {icon}
        <span className="truncate">{title}</span>
      </div>
      <div className="min-h-0 flex-1 overflow-hidden p-3">{children}</div>
    </div>
  );
}

function Chip({ children, tone = "plain" }: { children: ReactNode; tone?: "plain" | "accent" }) {
  return (
    <span
      className={cn(
        "rounded-sm border px-1.5 py-0.5 text-caption-xs-regular whitespace-nowrap",
        tone === "accent" ? "border-accent-strong text-accent-primary" : "border-subtle text-secondary"
      )}
    >
      {children}
    </span>
  );
}

function Bar({ value }: { value: number }) {
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-layer-1">
      <div className="h-full rounded-full bg-accent-primary" style={{ width: `${value}%` }} />
    </div>
  );
}

function Board({ t }: { t: TTranslate }) {
  const columns = [
    { name: "idea", items: ["item_theme", "item_status"] },
    { name: "todo", items: ["item_search", "item_roles"] },
    { name: "in_progress", items: ["module_billing"] },
  ];
  return (
    <div className="grid h-full grid-cols-3 gap-2">
      {columns.map((column) => (
        <div key={column.name} className="flex flex-col gap-2 rounded-md bg-surface-2 p-2">
          <span className="text-caption-sm-medium text-primary">{art(t, column.name)}</span>
          {column.items.map((item) => (
            <div key={item} className="flex flex-col gap-1.5 rounded-md border border-subtle bg-surface-1 p-2">
              <span className="truncate text-caption-sm-regular text-primary">{art(t, item)}</span>
              <span className="flex">
                <Chip>{art(t, column.name)}</Chip>
              </span>
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}

function Cycle({ t }: { t: TTranslate }) {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-body-sm-semibold text-primary">{art(t, "release")}</span>
        <Chip tone="accent">{art(t, "days_left")}</Chip>
      </div>
      <span className="text-caption-sm-regular text-secondary">{art(t, "date_range")}</span>
      <div className="flex items-center justify-between text-caption-sm-medium text-primary">
        <span>{art(t, "progress")}</span>
        <span>۶۰٪</span>
      </div>
      <Bar value={60} />
      {["item_search", "item_roles", "item_status"].map((item, index) => (
        <div key={item} className="flex items-center justify-between gap-2 border-b border-subtle pb-1.5">
          <span className="truncate text-caption-sm-regular text-primary">{art(t, item)}</span>
          <Chip>{art(t, index === 0 ? "done" : "in_progress")}</Chip>
        </div>
      ))}
    </div>
  );
}

function Modules({ t }: { t: TTranslate }) {
  const rows = [
    { name: "module_auth", value: 80 },
    { name: "module_billing", value: 45 },
    { name: "module_mobile", value: 15 },
  ];
  return (
    <div className="flex flex-col gap-2">
      {rows.map((row) => (
        <div key={row.name} className="flex flex-col gap-2 rounded-md border border-subtle p-2.5">
          <span className="flex items-center gap-2 text-caption-sm-medium text-primary">
            <ModuleOutline className="size-3.5 shrink-0" />
            {art(t, row.name)}
          </span>
          <Bar value={row.value} />
        </div>
      ))}
    </div>
  );
}

function Views({ t }: { t: TTranslate }) {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-caption-sm-medium text-primary">{art(t, "filters")}</span>
        <Chip tone="accent">{art(t, "priority_high")}</Chip>
        <Chip tone="accent">{art(t, "assigned_me")}</Chip>
        <Chip tone="accent">{art(t, "due_week")}</Chip>
      </div>
      {["item_theme", "item_search", "item_roles", "item_status"].map((item) => (
        <div key={item} className="flex items-center justify-between gap-2 border-b border-subtle pb-1.5">
          <span className="flex min-w-0 items-center gap-2 text-caption-sm-regular text-primary">
            <WorkItemsOutline className="size-3.5 shrink-0" />
            <span className="truncate">{art(t, item)}</span>
          </span>
          <Chip>{art(t, "priority_high")}</Chip>
        </div>
      ))}
    </div>
  );
}

function Page({ t }: { t: TTranslate }) {
  return (
    <div className="flex flex-col gap-3">
      <span className="text-h5-semibold text-primary">{art(t, "page_title")}</span>
      {["page_line_1", "page_line_2", "page_line_3"].map((line) => (
        <span key={line} className="flex items-center gap-2 text-body-xs-regular text-secondary">
          <span className="size-3 shrink-0 rounded-sm border border-strong" />
          {art(t, line)}
        </span>
      ))}
    </div>
  );
}

const SCENES = {
  "work-items": { Icon: WorkItemsOutline, Content: Board },
  cycles: { Icon: CyclesOutline, Content: Cycle },
  modules: { Icon: ModuleOutline, Content: Modules },
  views: { Icon: ViewsOutline, Content: Views },
  pages: { Icon: PagesOutline, Content: Page },
};

type Props = {
  step: TTourSteps;
  image: string | undefined;
  alt: string;
};

export function TourArt({ step, image, alt }: Props) {
  const { t, currentLocale } = useTranslation();

  if (currentLocale !== "fa" || step === "welcome")
    return <img src={image} className="h-full w-full object-cover" alt={alt} />;

  const { Icon, Content } = SCENES[step];
  return (
    <div role="img" aria-label={alt} className="h-full w-full ps-6 pt-6">
      <Window icon={<Icon className="size-3.5 shrink-0" />} title={art(t, "project")}>
        <Content t={t} />
      </Window>
    </div>
  );
}
