/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
// propel
import { Avatar } from "@makeplane/propel/components/avatar";
import { Badge } from "@makeplane/propel/components/badge";
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { Checkbox } from "@makeplane/propel/components/checkbox";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Input } from "@makeplane/propel/components/input";
import { LinearProgress } from "@makeplane/propel/components/linear-progress";
import { Pill } from "@makeplane/propel/components/pill";
import { Switch } from "@makeplane/propel/components/switch";
import { AddOutline } from "@makeplane/propel/icons";

export type ControlValue = string | boolean | number;
export type ControlValues = Record<string, ControlValue>;

/** The languages the component samples can be shown in. The playground chrome stays in English. */
export const SAMPLE_LOCALES = [
  { value: "en", label: "English", dir: "ltr" },
  { value: "fr", label: "Français", dir: "ltr" },
  { value: "fa", label: "فارسی", dir: "rtl" },
  { value: "ar", label: "العربية", dir: "rtl" },
  { value: "tr-TR", label: "Türkçe", dir: "ltr" },
  { value: "zh-CN", label: "简体中文", dir: "ltr" },
  { value: "ru", label: "Русский", dir: "ltr" },
] as const;

export type SampleLocale = (typeof SAMPLE_LOCALES)[number]["value"];

/** The visible sample text inside each component, per language. */
export type SampleText = {
  createWorkItem: string;
  addWorkItem: string;
  inProgress: string;
  priority: string;
  notifyMe: string;
  typeName: string;
  headsUp: string;
  bannerBody: string;
};

export type SampleKey = keyof SampleText;

export const SAMPLE_TEXT: Record<SampleLocale, SampleText> = {
  en: {
    createWorkItem: "Create work item",
    addWorkItem: "Add work item",
    inProgress: "In progress",
    priority: "Priority",
    notifyMe: "Notify me",
    typeName: "Type a name",
    headsUp: "Heads up",
    bannerBody: "This change applies to every project in the workspace.",
  },
  fr: {
    createWorkItem: "Créer un élément de travail",
    addWorkItem: "Ajouter un élément de travail",
    inProgress: "En cours",
    priority: "Priorité",
    notifyMe: "Me prévenir",
    typeName: "Saisissez un nom",
    headsUp: "Attention",
    bannerBody: "Cette modification s'applique à tous les projets de l'espace de travail.",
  },
  fa: {
    createWorkItem: "ایجاد آیتم کاری",
    addWorkItem: "افزودن آیتم کاری",
    inProgress: "در حال انجام",
    priority: "اولویت",
    notifyMe: "به من اطلاع بده",
    typeName: "یک نام تایپ کنید",
    headsUp: "توجه",
    bannerBody: "این تغییر روی همه پروژه‌های فضای کاری اعمال می‌شود.",
  },
  ar: {
    createWorkItem: "إنشاء عنصر عمل",
    addWorkItem: "إضافة عنصر عمل",
    inProgress: "قيد التنفيذ",
    priority: "الأولوية",
    notifyMe: "أخبرني",
    typeName: "اكتب اسمًا",
    headsUp: "تنبيه",
    bannerBody: "ينطبق هذا التغيير على جميع المشاريع في مساحة العمل.",
  },
  "tr-TR": {
    createWorkItem: "İş öğesi oluştur",
    addWorkItem: "İş öğesi ekle",
    inProgress: "Devam ediyor",
    priority: "Öncelik",
    notifyMe: "Bana bildir",
    typeName: "Bir ad yazın",
    headsUp: "Dikkat",
    bannerBody: "Bu değişiklik çalışma alanındaki tüm projeler için geçerlidir.",
  },
  "zh-CN": {
    createWorkItem: "创建工作项",
    addWorkItem: "添加工作项",
    inProgress: "进行中",
    priority: "优先级",
    notifyMe: "通知我",
    typeName: "输入名称",
    headsUp: "注意",
    bannerBody: "此更改适用于工作区中的所有项目。",
  },
  ru: {
    createWorkItem: "Создать рабочий элемент",
    addWorkItem: "Добавить рабочий элемент",
    inProgress: "В процессе",
    priority: "Приоритет",
    notifyMe: "Уведомить меня",
    typeName: "Введите имя",
    headsUp: "Внимание",
    bannerBody: "Это изменение применяется ко всем проектам в рабочем пространстве.",
  },
};

export type ControlDef =
  | { key: string; label: string; type: "select"; options: readonly string[]; defaultValue: string }
  | { key: string; label: string; type: "boolean"; defaultValue: boolean }
  /** A text control. When `sample` is set, its default is the sample text of the active language. */
  | { key: string; label: string; type: "text"; defaultValue: string; sample?: SampleKey }
  | { key: string; label: string; type: "number"; min: number; max: number; defaultValue: number };

export type PlaygroundEntry = {
  id: string;
  name: string;
  /** The card name on the reference page this entry controls, as in COMPONENT_NAMES. */
  dsName: string;
  importPath: string;
  description: string;
  controls: ControlDef[];
  render: (values: ControlValues, sample: SampleText) => ReactNode;
};

const BUTTON_VARIANTS = ["primary", "secondary", "tertiary", "ghost", "danger", "danger-outline"] as const;
const BUTTON_SIZES = ["xs", "sm", "md", "lg"] as const;

/** The default value of a control in the given sample language. */
export function controlDefault(control: ControlDef, locale: SampleLocale): ControlValue {
  if (control.type === "text" && control.sample) return SAMPLE_TEXT[locale][control.sample];
  return control.defaultValue;
}

/** Reads a control value as a string, falling back to the default when the value has another type. */
function text(values: ControlValues, key: string, fallback: string): string {
  const value = values[key];
  return typeof value === "string" ? value : fallback;
}

function flag(values: ControlValues, key: string): boolean {
  return values[key] === true;
}

function num(values: ControlValues, key: string, fallback: number): number {
  const value = values[key];
  return typeof value === "number" ? value : fallback;
}

/**
 * The components the playground can drive with controls. Each entry lists its controls and
 * renders the component from the values the controls hold, so every change re-renders the preview.
 */
export const PLAYGROUND_ENTRIES: PlaygroundEntry[] = [
  {
    id: "button",
    name: "Button",
    dsName: "Button",
    importPath: "@makeplane/propel/components/button",
    description: "Primary text action with an optional leading icon, loading and disabled states.",
    controls: [
      { key: "variant", label: "Variant", type: "select", options: BUTTON_VARIANTS, defaultValue: "primary" },
      { key: "size", label: "Size", type: "select", options: BUTTON_SIZES, defaultValue: "md" },
      { key: "label", label: "Label", type: "text", defaultValue: "Create work item", sample: "createWorkItem" },
      { key: "icon", label: "Leading icon", type: "boolean", defaultValue: false },
      { key: "loading", label: "Loading", type: "boolean", defaultValue: false },
      { key: "disabled", label: "Disabled", type: "boolean", defaultValue: false },
    ],
    render: (values) => (
      <Button
        stretch="auto"
        label={text(values, "label", "Label")}
        variant={text(values, "variant", "primary") as (typeof BUTTON_VARIANTS)[number]}
        size={text(values, "size", "md") as (typeof BUTTON_SIZES)[number]}
        icon={flag(values, "icon") ? <Icon icon={AddOutline} /> : undefined}
        loading={flag(values, "loading")}
        disabled={flag(values, "disabled")}
      />
    ),
  },
  {
    id: "icon-button",
    name: "IconButton",
    dsName: "IconButton",
    importPath: "@makeplane/propel/components/icon-button",
    description: "Square, icon-only action. Needs an accessible label; can show it in a tooltip.",
    controls: [
      { key: "variant", label: "Variant", type: "select", options: BUTTON_VARIANTS, defaultValue: "secondary" },
      { key: "size", label: "Size", type: "select", options: BUTTON_SIZES, defaultValue: "md" },
      { key: "loading", label: "Loading", type: "boolean", defaultValue: false },
      { key: "disabled", label: "Disabled", type: "boolean", defaultValue: false },
    ],
    render: (values, sample) => (
      <IconButton
        aria-label={sample.addWorkItem}
        icon={<Icon icon={AddOutline} />}
        variant={text(values, "variant", "secondary") as (typeof BUTTON_VARIANTS)[number]}
        size={text(values, "size", "md") as (typeof BUTTON_SIZES)[number]}
        loading={flag(values, "loading")}
        disabled={flag(values, "disabled")}
      />
    ),
  },
  {
    id: "badge",
    name: "Badge",
    dsName: "Badge",
    importPath: "@makeplane/propel/components/badge",
    description: "Small status label. Use for counts, states and tags.",
    controls: [
      {
        key: "variant",
        label: "Variant",
        type: "select",
        options: ["neutral", "brand", "info", "success", "warning", "danger"],
        defaultValue: "info",
      },
      { key: "size", label: "Size", type: "select", options: ["sm", "md"], defaultValue: "md" },
      { key: "label", label: "Label", type: "text", defaultValue: "In progress", sample: "inProgress" },
    ],
    render: (values) => (
      <Badge
        label={text(values, "label", "Badge")}
        variant={text(values, "variant", "info") as "info"}
        size={text(values, "size", "md") as "md"}
      />
    ),
  },
  {
    id: "pill",
    name: "Pill",
    dsName: "Pill / PillGroup / IconPill",
    importPath: "@makeplane/propel/components/pill",
    description: "Selectable or removable chip. Can show a loading or placeholder state.",
    controls: [
      { key: "variant", label: "Variant", type: "select", options: ["outline", "ghost"], defaultValue: "outline" },
      { key: "size", label: "Size", type: "select", options: ["sm", "md"], defaultValue: "md" },
      { key: "label", label: "Label", type: "text", defaultValue: "Priority", sample: "priority" },
      { key: "loading", label: "Loading", type: "boolean", defaultValue: false },
      { key: "placeholder", label: "Placeholder", type: "boolean", defaultValue: false },
    ],
    render: (values) => (
      <Pill
        label={text(values, "label", "Pill")}
        variant={text(values, "variant", "outline") as "outline"}
        size={text(values, "size", "md") as "md"}
        loading={flag(values, "loading")}
        placeholder={flag(values, "placeholder")}
      />
    ),
  },
  {
    id: "avatar",
    name: "Avatar",
    dsName: "Avatar",
    importPath: "@makeplane/propel/components/avatar",
    description: "User avatar with an initials fallback. Hover tooltip is optional.",
    controls: [
      { key: "size", label: "Size", type: "select", options: ["2xs", "xs", "sm", "md", "lg"], defaultValue: "md" },
      { key: "initials", label: "Initials", type: "text", defaultValue: "AL" },
      { key: "tooltip", label: "Show tooltip", type: "boolean", defaultValue: false },
    ],
    render: (values) => {
      const name = text(values, "initials", "AL");
      return (
        <Avatar
          size={text(values, "size", "md") as "md"}
          fallback={name}
          alt="Ada Lovelace"
          tooltip={flag(values, "tooltip") ? "Ada Lovelace" : undefined}
        />
      );
    },
  },
  {
    id: "checkbox",
    name: "Checkbox",
    dsName: "Checkbox / CheckboxField",
    importPath: "@makeplane/propel/components/checkbox",
    description: "Boolean choice with an optional label. A bare box needs an aria-label.",
    controls: [
      { key: "label", label: "Label", type: "text", defaultValue: "Notify me", sample: "notifyMe" },
      { key: "disabled", label: "Disabled", type: "boolean", defaultValue: false },
    ],
    render: (values) => <Checkbox label={text(values, "label", "Checkbox")} disabled={flag(values, "disabled")} />,
  },
  {
    id: "switch",
    name: "Switch",
    dsName: "Switch / SwitchField",
    importPath: "@makeplane/propel/components/switch",
    description: "On/off toggle for a setting that takes effect immediately.",
    controls: [
      { key: "size", label: "Size", type: "select", options: ["sm", "md"], defaultValue: "md" },
      { key: "disabled", label: "Disabled", type: "boolean", defaultValue: false },
    ],
    render: (values) => (
      <Switch
        aria-label="Playground switch"
        size={text(values, "size", "md") as "md"}
        disabled={flag(values, "disabled")}
      />
    ),
  },
  {
    id: "input",
    name: "Input",
    dsName: "Input / InputGroup",
    importPath: "@makeplane/propel/components/input",
    description: "Single-line text field.",
    controls: [
      { key: "size", label: "Size", type: "select", options: ["sm", "md", "lg"], defaultValue: "md" },
      { key: "placeholder", label: "Placeholder", type: "text", defaultValue: "Type a name", sample: "typeName" },
      { key: "disabled", label: "Disabled", type: "boolean", defaultValue: false },
    ],
    render: (values) => (
      <Input
        aria-label="Playground input"
        size={text(values, "size", "md") as "md"}
        placeholder={text(values, "placeholder", "")}
        disabled={flag(values, "disabled")}
      />
    ),
  },
  {
    id: "linear-progress",
    name: "LinearProgress",
    dsName: "LinearProgress",
    importPath: "@makeplane/propel/components/linear-progress",
    description: "Determinate progress bar with an optional value label.",
    controls: [
      { key: "size", label: "Size", type: "select", options: ["sm", "md"], defaultValue: "md" },
      {
        key: "variant",
        label: "Variant",
        type: "select",
        options: ["brand", "success", "warning", "danger"],
        defaultValue: "brand",
      },
      { key: "value", label: "Value", type: "number", min: 0, max: 100, defaultValue: 60 },
      { key: "showValue", label: "Show value", type: "boolean", defaultValue: false },
    ],
    render: (values) => (
      <LinearProgress
        aria-label="Playground progress"
        size={text(values, "size", "md") as "md"}
        variant={text(values, "variant", "brand") as "brand"}
        value={num(values, "value", 60)}
        showValue={flag(values, "showValue")}
      />
    ),
  },
  {
    id: "banner",
    name: "Banner",
    dsName: "Banner",
    importPath: "@makeplane/propel/components/banner",
    description: "Full-width message that tells the user something about the page or their data.",
    controls: [
      {
        key: "variant",
        label: "Variant",
        type: "select",
        options: ["info", "success", "warning", "danger"],
        defaultValue: "info",
      },
      { key: "title", label: "Title", type: "text", defaultValue: "Heads up", sample: "headsUp" },
      {
        key: "description",
        label: "Description",
        type: "text",
        defaultValue: "This change applies to every project in the workspace.",
        sample: "bannerBody",
      },
    ],
    render: (values) => (
      <Banner
        placement="inline"
        variant={text(values, "variant", "info") as "info"}
        title={text(values, "title", "")}
        description={text(values, "description", "")}
      />
    ),
  },
];
