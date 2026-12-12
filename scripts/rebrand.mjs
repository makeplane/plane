/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// Shows the product under its own name. Run again after taking upstream changes:
//   node scripts/rebrand.mjs          rewrites
//   node scripts/rebrand.mjs --check  lists the files that still carry the old name
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const NAME = "Projia";
const root = fileURLToPath(new URL("..", import.meta.url));

// The old name as a word of its own: not part of an identifier, header, host or the copyright holder.
const OLD_NAME = /(?<![A-Za-z0-9_\-./@])Plane(?![A-Za-z0-9_])(?!\.so)(?! Software)/g;

const SCOPE = [
  "packages/i18n/src/locales",
  "packages/i18n/locales",
  "packages/constants/src",
  "packages/blocks/src",
  "apps/web",
  "apps/admin",
  "apps/space",
  "apps/api/templates",
  "apps/api/plane",
];
const EXCLUDED = /(^|\/)(migrations|tests?|node_modules)\/|\.test\.|\.d\.ts$|^apps\/api\/plane\/db\/models\//;
const INCLUDED = /\.(tsx?|json|webmanifest|html|py)$/;

const TURKISH = { deki: "daki", de: "da", den: "dan", e: "ya", ye: "ya", i: "yı", yi: "yı", in: "nın", le: "yla" };
const KOREAN = [
  ["으로", "로"],
  ["을", "를"],
  ["은", "는"],
  ["이", "가"],
  ["과", "와"],
];

const EXACT = [
  ["your plane account", `your ${NAME} account`],
  ["обліковий запис plane", `обліковий запис ${NAME}`],
  ["Work in plane happens", `Work in ${NAME} happens`],
  ["Team Plane <team@mailer.plane.so>", `${NAME} <no-reply@localhost>`],
];

// JSON escapes such as \n would otherwise glue a letter to the front of the word.
const replaceName = (text) =>
  text
    .split(/(\\[ntr])/)
    .map((part, index) => (index % 2 ? part : part.replace(OLD_NAME, NAME)))
    .join("");

const agree = (text, path) => {
  if (path.includes("/locales/tr-TR/"))
    return text.replace(new RegExp(`${NAME}'(\\p{L}+)`, "gu"), (all, suffix) =>
      TURKISH[suffix] ? `${NAME}'${TURKISH[suffix]}` : all
    );
  if (path.includes("/locales/ko/"))
    return KOREAN.reduce((out, [from, to]) => out.replaceAll(`${NAME}${from}`, `${NAME}${to}`), text);
  return text;
};

const rewriteCodeLine = (line) => (/^\s*(\/\/|\/\*|\*|\{\/\*|import\s)/.test(line) ? line : replaceName(line));

const rewritePythonLine = (line) =>
  /^\s*#/.test(line) ? line : line.replace(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'/g, replaceName);

export function rewrite(text, path) {
  const exact = EXACT.reduce((out, [from, to]) => out.replaceAll(from, to), text);
  const perLine = /\.tsx?$/.test(path) ? rewriteCodeLine : path.endsWith(".py") ? rewritePythonLine : replaceName;
  // the separators are kept, so CRLF files stay CRLF
  const out = exact
    .split(/(\r?\n)/)
    .map((part, index) => (index % 2 ? part : perLine(part)))
    .join("");
  return out === text ? text : agree(out, path);
}

function userFacingFiles() {
  return execFileSync("git", ["ls-files", "-z", "--cached", "--others", "--exclude-standard", ...SCOPE], {
    cwd: root,
    encoding: "utf8",
    maxBuffer: 64 * 1024 * 1024,
  })
    .split("\0")
    .filter((path) => INCLUDED.test(path) && !EXCLUDED.test(path) && existsSync(root + path));
}

function changes() {
  return userFacingFiles().flatMap((path) => {
    const before = readFileSync(root + path, "utf8");
    const after = rewrite(before, path);
    return after === before ? [] : [{ path, after }];
  });
}

export const filesWithOldName = () => changes().map((change) => change.path);

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const found = changes();
  if (process.argv.includes("--check")) {
    for (const { path } of found) console.log(path);
    process.exitCode = found.length ? 1 : 0;
  } else {
    for (const { path, after } of found) writeFileSync(root + path, after);
    console.log(`rewrote ${found.length} files`);
  }
}
