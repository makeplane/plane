/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { findNewHits, isHumanText, scanSource } from "./hardcoded.js";

const hit = (line: number, text: string) => ({ file: "a.tsx", line, text });

test("isHumanText accepts copy and rejects keys, constants, URLs and identifiers", () => {
  for (const s of ["Save changes", "Cancel", "No results found.", " Delete "]) assert.ok(isHumanText(s), s);
  for (const s of ["common.save", "work-item", "ADMIN_ROLE", "https://plane.so", "/settings", "onClick", "ok", "42"]) {
    assert.ok(!isHumanText(s), s);
  }
});

test("scanSource finds JSX text, attributes, expression arms and object props", () => {
  const src = [
    'const a = <div title="Open menu">Hello world</div>;',
    'const b = <p>{flag ? "Yes please" : t("no")}</p>;',
    'const c = { label: "Create project", key: "Create project" };',
    'const d = <span className="text-sm">{name ?? "Untitled"}</span>;',
    'const e = { title: "Delete " + name, label: "Save changes" as const };',
  ].join("\n");
  assert.deepEqual(
    scanSource("x.tsx", src).map((h) => [h.line, h.text]),
    [
      [1, "Open menu"],
      [1, "Hello world"],
      [2, "Yes please"],
      [3, "Create project"],
      [4, "Untitled"],
      [5, "Delete"],
      [5, "Save changes"],
    ]
  );
});

test("scanSource skips content on HTML elements but not on components", () => {
  const src = [
    'const a = <meta name="viewport" content="width=device-width, initial-scale=1" />;',
    'const b = <ConfirmModal content="Changes you made will be lost." />;',
    'const c = <div title="Open menu" />;',
  ].join("\n");
  assert.deepEqual(
    scanSource("x.tsx", src).map((h) => [h.line, h.text]),
    [
      [2, "Changes you made will be lost."],
      [3, "Open menu"],
    ]
  );
});

test("scanSource matches camelCase attributes by user-facing suffix", () => {
  const src = [
    'const a = <Search searchPlaceholder="Search projects" ariaLabel="Close dialog" />;',
    'const b = <Crumb crumbLabel="Settings" subHeading="All members" tooltip="Copy link" />;',
    'const c = <Select variantText="Primary option" Label="Not a prop" />;',
  ].join("\n");
  assert.deepEqual(
    scanSource("x.tsx", src).map((h) => [h.line, h.text]),
    [
      [1, "Search projects"],
      [1, "Close dialog"],
      [2, "Settings"],
      [2, "All members"],
      [2, "Copy link"],
      [3, "Primary option"],
    ]
  );
});

test("scanSource honours i18n-ignore on the same or previous line", () => {
  const src = [
    "// i18n-ignore: brand name",
    "const a = <b>Plane Cloud</b>;",
    'const c = { title: "Not ignored" };',
    'const b = { title: "Plane Cloud" }; // i18n-ignore: brand name',
    'const d = { title: "Also not ignored" };',
    "const e = (<div>",
    "{/* i18n-ignore: brand name */}<span>Plane Cloud</span>",
    "<button>Save changes</button>",
    "{/* i18n-ignore: brand name */}",
    "<span>Plane Cloud</span>",
    "{/* i18n-ignore: a */} <i>Plane</i> {/* b */}",
    "<button>Delete page</button>",
    "</div>);",
  ].join("\n");
  assert.deepEqual(
    scanSource("x.tsx", src).map((h) => h.line),
    [3, 5, 8, 12]
  );
});

test("scanSource does not honour i18n-ignore written as text in JSX children", () => {
  const src = [
    "const a = (<div>",
    "  <b>Wiki</b> // i18n-ignore: product name",
    "  // i18n-ignore: product name",
    "  <b>Argus</b>",
    "  <b>Plane</b> {/* i18n-ignore: product name */}",
    "</div>);",
  ].join("\n");
  assert.deepEqual(
    scanSource("x.tsx", src).map((h) => [h.line, h.text]),
    [
      [2, "Wiki"],
      [4, "Argus"],
    ]
  );
});

test("scanSource lets one i18n-ignore cover only a line with one string", () => {
  const src = [
    'const a = <Tip tooltipContent="Open settings"><b>Argus</b></Tip>; // i18n-ignore: product name',
    "// i18n-ignore: product name",
    'const b = <Tip tooltipContent="Open settings"><b>Argus</b></Tip>;',
    "const c = <b>Argus</b>; // i18n-ignore: product name",
  ].join("\n");
  assert.deepEqual(
    scanSource("x.tsx", src).map((h) => [h.line, h.text]),
    [
      [1, "Open settings"],
      [1, "Argus"],
      [3, "Open settings"],
      [3, "Argus"],
    ]
  );
});

test("scanSource does not honour i18n-ignore without a reason", () => {
  const src = [
    'const a = { title: "Plane Cloud" }; // i18n-ignore:',
    "const b = (<div>",
    "{/* i18n-ignore: */}",
    "<span>Plane Cloud</span>",
    "</div>);",
  ].join("\n");
  assert.deepEqual(
    scanSource("x.tsx", src).map((h) => h.line),
    [1, 4]
  );
});

test("scanSource follows variables to the strings they hold", () => {
  const src = [
    "function save() {",
    '  const message = cond ? error.error : "Failed to update default language";',
    '  setToast({ type: TOAST_TYPE.ERROR, title: t("error"), message });',
    "}",
    "function Badge() {",
    '  let label = "";',
    '  if (archived) label = "Archived";',
    "  return <span>{label}</span>;",
    "}",
    "function Menu() {",
    '  const name = "Open menu";',
    "  return <button title={name}>{name}</button>;",
    "}",
    "function Loop() {",
    '  let a = "First value";',
    "  let b = a;",
    "  a = b;",
    "  return <p>{a}</p>;",
    "}",
  ].join("\n");
  assert.deepEqual(
    scanSource("x.tsx", src).map((h) => [h.line, h.text]),
    [
      [2, "Failed to update default language"],
      [7, "Archived"],
      [11, "Open menu"],
      [15, "First value"],
    ]
  );
});

test("scanSource follows chained assignments and template interpolations", () => {
  const src = [
    "let a, b;",
    'a = b = "Save changes";',
    "const x = <p>{a}</p>;",
    'const kind = "Archived items";',
    "const y = <p>{`${kind}`}</p>;",
    'const z = <p title={`Open ${kind}`}>{`${count} ${done ? "Done now" : label}`}</p>;',
  ].join("\n");
  assert.deepEqual(
    scanSource("x.tsx", src).map((h) => [h.line, h.text]),
    [
      [2, "Save changes"],
      [4, "Archived items"],
      [6, "Open {}"],
      [6, "Done now"],
    ]
  );
});

test("scanSource follows compound assignments, destructuring defaults and for...of items", () => {
  const src = [
    'let label = t("items");',
    'label += " and more text";',
    "const a = <p>{label}</p>;",
    'const { message = "Something went wrong", code: text = "No code" } = props;',
    "const b = <p title={text}>{message}</p>;",
    'const Title = ({ heading = "Created date" }) => <h1>{heading}</h1>;',
    'const steps = ["First step"];',
    "for (const step of steps) rows.push(<li>{step}</li>);",
    'for (const tab of ["All tabs", t("done")]) rows.push(<li>{tab}</li>);',
    'const views = ["All views"];',
    "for (const view of [...views]) rows.push(<li>{view}</li>);",
    "let item;",
    'for (item of ["First item"]) rows.push(<li>{item}</li>);',
    "let name = props.name;",
    'name ??= "Untitled page";',
    "const c = <p>{name}</p>;",
  ].join("\n");
  assert.deepEqual(
    scanSource("x.tsx", src).map((h) => [h.line, h.text]),
    [
      [2, "and more text"],
      [4, "Something went wrong"],
      [4, "No code"],
      [6, "Created date"],
      [7, "First step"],
      [9, "All tabs"],
      [10, "All views"],
      [13, "First item"],
      [15, "Untitled page"],
    ]
  );
});

test("scanSource does not flag destructured or looped strings that are never shown", () => {
  const src = [
    'const { reason = "Not found" } = props;',
    "console.error(reason);",
    'for (const key of ["Some key"]) console.log(key);',
    "let step;",
    'for (step of ["Some step"]) console.log(step);',
    "const a = ({ reason, key, step }) => <p title={key}>{reason} {step}</p>;",
    'let total = "Total count";',
    'total += " of items";',
  ].join("\n");
  assert.deepEqual(scanSource("x.tsx", src), []);
});

test("scanSource reports followed strings in source order", () => {
  const src = ["const a = <b>{late}</b>;", "const c = <i>Second one</i>;", 'const late = "Third one";'].join("\n");
  assert.deepEqual(
    scanSource("x.tsx", src).map((h) => [h.line, h.text]),
    [
      [2, "Second one"],
      [3, "Third one"],
    ]
  );
});

test("scanSource does not follow parameters, unshown or shadowed variables, or ignored declarations", () => {
  const src = [
    "const Heading = ({ title }) => <h1>{title}</h1>;",
    'const reason = "Not found";',
    "console.error(reason);",
    "const Reason = ({ reason }) => <p>{reason}</p>;",
    "// i18n-ignore: product name",
    'const product = "Plane Cloud";',
    'const other = "Argus"; // i18n-ignore: product name',
    "const a = <b title={other}>{product}</b>;",
  ].join("\n");
  assert.deepEqual(scanSource("x.tsx", src), []);
});

test("findNewHits reports only strings missing from the base, ignoring moves", () => {
  const base = [hit(1, "Save"), hit(2, "Cancel"), hit(3, "Cancel")];
  const current = [hit(1, "Cancel"), hit(5, "Save"), hit(6, "Cancel"), hit(7, "Cancel"), hit(9, "Delete page")];
  assert.deepEqual(findNewHits(base, current), [hit(7, "Cancel"), hit(9, "Delete page")]);
});

test("findNewHits cancels strings that moved to another file", () => {
  const base = [
    { file: "old.tsx", line: 4, text: "Save" },
    { file: "old.tsx", line: 9, text: "Cancel" },
  ];
  const current = [
    { file: "new/a.tsx", line: 1, text: "Cancel" },
    { file: "new/b.tsx", line: 2, text: "Save" },
    { file: "new/b.tsx", line: 3, text: "Delete page" },
  ];
  assert.deepEqual(findNewHits(base, current), [{ file: "new/b.tsx", line: 3, text: "Delete page" }]);
});

test("findNewHits reports the added copy of an existing string, not the old one", () => {
  const old = { file: "b.tsx", line: 40, text: "Cancel" };
  const added = { file: "a.tsx", line: 3, text: "Cancel" };
  assert.deepEqual(
    findNewHits([old], [added, old], (h) => h === added),
    [added]
  );
  // Same file: a copy added above the old one shifts it down but is still the one reported.
  const above = hit(5, "Cancel");
  assert.deepEqual(
    findNewHits([hit(10, "Cancel")], [above, hit(11, "Cancel")], (h) => h === above),
    [above]
  );
});
