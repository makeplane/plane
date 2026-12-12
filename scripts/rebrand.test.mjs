/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { filesWithOldName, rewrite } from "./rebrand.mjs";

const locale = (name) => `packages/i18n/src/locales/${name}/common.json`;

test("a translated value takes the new name and its key stays", () => {
  assert.equal(rewrite('"plane_pro": "Plane Pro",', locale("en")), '"plane_pro": "Projia Pro",');
  assert.equal(rewrite('"a": "让Plane工作"', locale("zh-CN")), '"a": "让Projia工作"');
  assert.equal(rewrite(String.raw`"a": "Hi.\nPlane is here"`, locale("en")), String.raw`"a": "Hi.\nProjia is here"`);
});

test("words that only look like the name stay", () => {
  for (const text of [
    '"Planes"',
    "<PlaneLogo />",
    '"X-Plane-Event"',
    '"https://docs.Plane.so"',
    "Plane Software, Inc.",
  ])
    assert.equal(rewrite(text, "apps/web/a.tsx"), text);
});

test("comments and imports of code files stay", () => {
  const code = ["// Plane imports", " * Plane's menu", "{/* Plane */}", 'import { Plane } from "x";'].join("\r\n");
  assert.equal(rewrite(code, "apps/web/a.tsx"), code);
  assert.equal(rewrite("  Welcome to Plane\r\n", "apps/web/a.tsx"), "  Welcome to Projia\r\n");
});

test("python changes only inside strings", () => {
  assert.equal(rewrite('subject = "Test from Plane"', "apps/api/plane/a.py"), 'subject = "Test from Projia"');
  assert.equal(rewrite("# Plane sends mail", "apps/api/plane/a.py"), "# Plane sends mail");
  assert.equal(rewrite("x = Plane.objects", "apps/api/plane/a.py"), "x = Plane.objects");
});

test("the default sender does not use Plane's mail domain", () => {
  assert.equal(rewrite('"Team Plane <team@mailer.plane.so>"', "apps/api/plane/a.py"), '"Projia <no-reply@localhost>"');
});

test("the few lower-case spellings take the new name", () => {
  for (const text of ["your plane account", "обліковий запис plane", "Work in plane happens"])
    assert.ok(!rewrite(`"a": "${text}"`, locale("en")).includes("plane"));
});

test("Turkish suffixes agree with the new name", () => {
  assert.equal(
    rewrite("Plane'de Plane'e Plane'in Plane'i Plane'deki Plane'yi", locale("tr-TR")),
    "Projia'da Projia'ya Projia'nın Projia'yı Projia'daki Projia'yı"
  );
});

test("Korean particles agree with the new name", () => {
  assert.equal(
    rewrite("Plane을 Plane은 Plane이 Plane과 Plane으로 Plane에서", locale("ko")),
    "Projia를 Projia는 Projia가 Projia와 Projia로 Projia에서"
  );
});

test("a second run changes nothing", () => {
  const once = rewrite('"a": "Plane"', locale("en"));
  assert.equal(rewrite(once, locale("en")), once);
});

test("no user-facing file still carries the old name", () => {
  assert.deepEqual(filesWithOldName(), []);
});

test("emails show no Plane logo and link to none of Plane's sites", () => {
  const root = "apps/api/templates";
  const theirs =
    /(?:href|src)="[^"]*(?:planepowers|forum\.plane\.so|github\.com\/makeplane|plane\.(?:so|sh)\/|new-logo)[^"]*"/;
  const found = readdirSync(root, { recursive: true })
    .filter((name) => name.endsWith(".html"))
    .filter((name) => theirs.test(readFileSync(join(root, name), "utf8")));
  assert.deepEqual(found, []);
});
