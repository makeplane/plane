/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// Usage:
//   tsx packages/i18n/scripts/hardcoded-check.ts                    # Report hardcoded strings by package
//   tsx packages/i18n/scripts/hardcoded-check.ts --ci               # Exit 1 if this change adds hardcoded strings
//   tsx packages/i18n/scripts/hardcoded-check.ts --ci --base <ref>  # Compare against <ref> (default origin/preview)
//   tsx packages/i18n/scripts/hardcoded-check.ts --ci --allow-new   # List new hardcoded strings but exit 0

import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

import type { Hit } from "./lib/hardcoded.js";
import { findNewHits, isScannedFile, scanSource } from "./lib/hardcoded.js";

const REPO_ROOT = path.resolve(import.meta.dirname, "../../..");

function fmt(n: number): string {
  return n.toLocaleString("en-US");
}

function git(args: string[]): string {
  return execFileSync("git", args, { cwd: REPO_ROOT, maxBuffer: 1e9, stdio: ["ignore", "pipe", "pipe"] }).toString();
}

function readWorkingFile(file: string): string | null {
  const full = path.join(REPO_ROOT, file);
  return fs.existsSync(full) ? fs.readFileSync(full, "utf-8") : null;
}

/** 1-based line numbers of `file` in the working tree that differ from `mergeBase`. */
function changedLines(mergeBase: string, file: string): Set<number> {
  const lines = new Set<number>();
  const diff = git(["diff", "-U0", "--no-color", "--no-ext-diff", mergeBase, "--", file]);
  for (const [, start, count] of diff.matchAll(/^@@ -\S+ \+(\d+)(?:,(\d+))? @@/gm)) {
    for (let n = 0; n < Number(count ?? 1); n++) lines.add(Number(start) + n);
  }
  return lines;
}

function report(): void {
  // -z keeps non-ASCII paths unquoted.
  const files = git(["ls-files", "-z", "apps", "packages"]).split("\0").filter(isScannedFile);
  const hits = files.flatMap((file) => {
    const source = readWorkingFile(file);
    return source === null ? [] : scanSource(file, source);
  });
  const byPackage = new Map<string, number>();
  for (const hit of hits) {
    const pkg = hit.file.split("/").slice(0, 2).join("/");
    byPackage.set(pkg, (byPackage.get(pkg) ?? 0) + 1);
  }
  const fileCount = new Set(hits.map((h) => h.file)).size;
  console.log(`Hardcoded user-facing strings: ${fmt(hits.length)} in ${fmt(fileCount)} files\n`);
  for (const [pkg, n] of [...byPackage].toSorted((a, b) => b[1] - a[1])) {
    console.log(`  ${fmt(n).padStart(6)}  ${pkg}`);
  }
}

/**
 * Fails only on strings this change adds. All changed files are compared as one set against their
 * versions at the merge base, so a string that only moved between files (rename, extract, flatten)
 * cancels out. A missing base ref skips the check locally (e.g. origin/preview not fetched) but fails
 * it in CI, where the checkout always provides the base: there it means the check itself is broken.
 * Any other error throws, so the check never passes without running.
 */
function ci(baseRef: string, allowNew: boolean): void {
  let mergeBase: string;
  try {
    mergeBase = git(["merge-base", baseRef, "HEAD"]).trim();
  } catch (error) {
    console.error(error instanceof Error ? error.message : error);
    if (process.env.GITHUB_ACTIONS) {
      console.log(
        `::error title=i18n hardcoded strings::Could not find the merge base with ${baseRef}. Check the workflow's checkout fetch-depth and --base.`
      );
      process.exit(1);
    }
    console.warn(`Skipping hardcoded string check: could not compare against ${baseRef}.`);
    return;
  }

  let baseHits: Hit[] = [];
  let headHits: Hit[] = [];
  const changed = new Map<string, Set<number>>();
  // --no-renames lists a rename as delete + add, so both sides are scanned.
  const entries = git(["diff", "--name-status", "--no-renames", "-z", mergeBase]).split("\0").filter(Boolean);
  // git diff never lists untracked files, so a local run before `git add` would miss new files.
  // CI checkouts have none. They count as added, with every line changed.
  const untracked = new Set(git(["ls-files", "--others", "--exclude-standard", "-z"]).split("\0").filter(Boolean));
  for (const file of untracked) entries.push("A", file);
  for (let i = 0; i + 1 < entries.length; i += 2) {
    const [status, file] = [entries[i], entries[i + 1]];
    if (!isScannedFile(file)) continue;
    if (status !== "A") baseHits = baseHits.concat(scanSource(file, git(["show", `${mergeBase}:${file}`])));
    const head = readWorkingFile(file);
    if (head === null) continue;
    headHits = headHits.concat(scanSource(file, head));
    changed.set(file, changedLines(mergeBase, file));
  }

  const added = findNewHits(
    baseHits,
    headHits,
    (hit) => untracked.has(hit.file) || (changed.get(hit.file)?.has(hit.line) ?? false)
  );
  if (added.length === 0) {
    console.log(`Hardcoded string check passed: no new hardcoded strings since ${baseRef}.`);
    return;
  }
  console.error(`${added.length} new hardcoded user-facing string(s) since ${baseRef}:\n`);
  for (const hit of added) console.error(`  ${hit.file}:${hit.line}  ${JSON.stringify(hit.text)}`);
  console.error(
    "\nMove these strings to packages/i18n/src/locales and use t(), or add `// i18n-ignore: <reason>` " +
      "on the same line or on a comment-only line above when the string must not be translated."
  );
  if (!allowNew) process.exit(1);
  // The strings stay hardcoded and unmarked, so the report keeps listing them until they are translated.
  console.warn("\nNot failing: --allow-new is set.");
  if (process.env.GITHUB_ACTIONS) {
    console.log(
      `::warning title=i18n hardcoded strings::${added.length} new hardcoded string(s) allowed by --allow-new.`
    );
  }
}

const argv = process.argv.slice(2);
if (argv.includes("--ci")) {
  const baseIndex = argv.indexOf("--base");
  ci((baseIndex >= 0 ? argv[baseIndex + 1] : undefined) ?? "origin/preview", argv.includes("--allow-new"));
} else {
  report();
}
