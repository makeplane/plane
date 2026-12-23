/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import ts from "typescript";

/** JSX attributes whose string values are shown to users. Compound names are matched by `JSX_ATTR_SUFFIX`. */
const JSX_ATTRS = new Set([
  "placeholder",
  "title",
  "label",
  "aria-label",
  "alt",
  "description",
  "tooltip",
  "tooltipContent",
  "message",
  "subtitle",
  "heading",
  "text",
  "header",
  "content",
  "hint",
  "caption",
]);

/** camelCase attribute names ending in a user-facing word, e.g. `searchPlaceholder`, `crumbLabel`, `confirmText`. */
const JSX_ATTR_SUFFIX = /[a-z](Label|Title|Placeholder|Text|Message|Heading|Tooltip)$/;

const isUserFacingAttr = (name: string) => JSX_ATTRS.has(name) || JSX_ATTR_SUFFIX.test(name);

/** Object property names whose string values are shown to users. */
const OBJECT_KEYS = new Set([
  "title",
  "message",
  "label",
  "description",
  "placeholder",
  "subtitle",
  "subTitle",
  "heading",
  "tooltip",
  "helperText",
  "text",
  "buttonText",
  "errorMessage",
]);

/** `i18n-ignore:` followed by a reason; a marker with no reason does not count. */
const IGNORE_MARKER = /i18n-ignore:\s*[^\s*]/;
/** A trimmed line holding nothing but one `//`, `/* *\/` or `{/* *\/}` comment. */
const COMMENT_ONLY_LINE = /^(\/\/.*|\/\*((?!\*\/).)*\*\/|\{\/\*((?!\*\/).)*\*\/\})$/;

/** Repo-relative paths the scan covers: frontend `.ts`/`.tsx` minus tests, stories, scripts and non-UI packages. */
export function isScannedFile(file: string): boolean {
  if (!/^(apps\/(web|admin|space)|packages)\//.test(file)) return false;
  if (!/\.tsx?$/.test(file) || /\.(test|spec|stories|d)\.tsx?$/.test(file)) return false;
  return !/(__tests__|\/tests?\/|\/scripts\/|^packages\/(i18n|codemods)\/)/.test(file);
}

/** True when a string reads as human-facing copy rather than a key, slug, constant, URL or identifier. */
export function isHumanText(raw: string): boolean {
  const s = raw.trim();
  if (!/[A-Za-z]{2}/.test(s)) return false;
  if (/^[a-z0-9_.:\-/]+$/.test(s)) return false; // i18n key, slug, class name, path
  if (/^[A-Z0-9_]+$/.test(s)) return false; // CONSTANT
  if (/^(https?:|\/|#|\.|@)/.test(s)) return false; // URL, path, selector, handle
  if (/^[a-z]+[A-Z]\w*$/.test(s)) return false; // camelCase identifier
  return /\s/.test(s) || /^[A-Z][a-z]+/.test(s);
}

export interface Hit {
  file: string;
  line: number;
  text: string;
}

/**
 * 1-based lines holding an ignore marker inside a real comment. Comments are read from the trivia
 * before each token; JSX text is skipped, since a `//` written in JSX children is text that renders.
 */
function markerLines(sf: ts.SourceFile): Set<number> {
  const found = new Set<number>();
  const visit = (node: ts.Node) => {
    const children = node.getChildren(sf);
    if (children.length > 0) {
      children.forEach(visit);
      return;
    }
    if (node.kind === ts.SyntaxKind.JsxText) return;
    // Trailing ranges hold comments before the first line break of the trivia, leading ranges the rest.
    const ranges = [
      ...(ts.getTrailingCommentRanges(sf.text, node.pos) ?? []),
      ...(ts.getLeadingCommentRanges(sf.text, node.pos) ?? []),
    ];
    for (const range of ranges) {
      const match = IGNORE_MARKER.exec(sf.text.slice(range.pos, range.end));
      if (match) found.add(sf.getLineAndCharacterOfPosition(range.pos + match.index).line + 1);
    }
  };
  visit(sf);
  return found;
}

/** `content` on a lowercase HTML element (e.g. `<meta content>`) is markup, never shown to users. */
function isHtmlContentAttr(attr: ts.JsxAttribute, sf: ts.SourceFile): boolean {
  const tag = attr.parent.parent.tagName;
  return attr.name.getText(sf) === "content" && ts.isIdentifier(tag) && /^[a-z]/.test(tag.text);
}

/** Operators whose result can hold text from either side. */
const BOTH_SIDES = new Set<ts.SyntaxKind>([
  ts.SyntaxKind.BarBarToken,
  ts.SyntaxKind.QuestionQuestionToken,
  ts.SyntaxKind.PlusToken,
  ts.SyntaxKind.BarBarEqualsToken,
  ts.SyntaxKind.QuestionQuestionEqualsToken,
  ts.SyntaxKind.PlusEqualsToken,
]);
/** Operators where only the right side shows: `cond && "text"`, and `a = b = "text"`. */
const RIGHT_SIDE = new Set<ts.SyntaxKind>([
  ts.SyntaxKind.AmpersandAmpersandToken,
  ts.SyntaxKind.EqualsToken,
  ts.SyntaxKind.AmpersandAmpersandEqualsToken,
]);

/** Checker over this one file, used only to look up which declaration a name refers to. */
function createFileChecker(sf: ts.SourceFile): ts.TypeChecker {
  const options: ts.CompilerOptions = { noLib: true, noResolve: true, types: [] };
  const host: ts.CompilerHost = {
    ...ts.createCompilerHost(options),
    getSourceFile: (name) => (name === sf.fileName ? sf : undefined),
  };
  return ts.createProgram([sf.fileName], options, host).getTypeChecker();
}

/** Every write to a plain name in the file: `name = value`, `name += value` and the like, and `for (name of items)`. */
function collectAssignments(sf: ts.SourceFile): { name: ts.Identifier; value: ts.Expression }[] {
  const found: { name: ts.Identifier; value: ts.Expression }[] = [];
  const visit = (node: ts.Node) => {
    if (
      ts.isBinaryExpression(node) &&
      node.operatorToken.kind >= ts.SyntaxKind.FirstAssignment &&
      node.operatorToken.kind <= ts.SyntaxKind.LastAssignment &&
      ts.isIdentifier(node.left)
    ) {
      found.push({ name: node.left, value: node.right });
    } else if (ts.isForOfStatement(node) && ts.isIdentifier(node.initializer)) {
      found.push({ name: node.initializer, value: node.expression });
    }
    ts.forEachChild(node, visit);
  };
  visit(sf);
  return found;
}

/** Find hardcoded user-facing strings in one source file. */
export function scanSource(file: string, source: string): Hit[] {
  const sf = ts.createSourceFile(
    file,
    source,
    ts.ScriptTarget.Latest,
    true,
    file.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS
  );
  const lines = source.split("\n");
  const markers = markerLines(sf);
  // Built on first use: most of the scan time goes here, and many files never need it.
  let fileChecker: ts.TypeChecker | undefined;
  const checker = () => (fileChecker ??= createFileChecker(sf));
  const assignments = collectAssignments(sf);
  const followed = new Set<ts.Declaration>();
  // Keyed by start position, so a string reached through several uses of a variable is reported once.
  const hitsByStart = new Map<number, Hit>();

  // Escape hatch: marker on the same line, or on a comment-only line directly above.
  const isMarked = (line: number) =>
    markers.has(line) || (markers.has(line - 1) && COMMENT_ONLY_LINE.test(lines[line - 2]?.trim() ?? ""));

  const add = (node: ts.Node, text: string) => {
    const start = node.getStart();
    const line = sf.getLineAndCharacterOfPosition(start).line + 1;
    hitsByStart.set(start, { file, line, text: text.trim().replace(/\s+/g, " ") });
  };

  // Scan what a same-file variable can hold: its initializer, the items it loops over, its
  // destructuring default and every value assigned to it. Plain parameters and imports are not followed.
  const follow = (symbol: ts.Symbol | undefined) => {
    for (const declaration of symbol?.declarations ?? []) {
      if (!ts.isVariableDeclaration(declaration) && !ts.isBindingElement(declaration)) continue;
      if (!ts.isIdentifier(declaration.name)) continue;
      if (followed.has(declaration)) continue;
      followed.add(declaration);
      const { text } = declaration.name;
      const loop = declaration.parent.parent;
      literals(ts.isForOfStatement(loop) ? loop.expression : declaration.initializer);
      for (const { name, value } of assignments) {
        if (name.text === text && checker().getSymbolAtLocation(name) === symbol) literals(value);
      }
    }
  };

  // Collect string literals from an expression, following variables and ternary and ||/??/&& arms.
  const literals = (e: ts.Expression | undefined) => {
    if (!e) return;
    if (ts.isStringLiteral(e) || ts.isNoSubstitutionTemplateLiteral(e)) {
      if (isHumanText(e.text)) add(e, e.text);
    } else if (ts.isTemplateExpression(e)) {
      const parts = [e.head.text, ...e.templateSpans.map((span) => span.literal.text)];
      if (isHumanText(parts.join(""))) add(e, parts.join("{}"));
      for (const span of e.templateSpans) literals(span.expression);
    } else if (ts.isIdentifier(e)) {
      follow(checker().getSymbolAtLocation(e));
    } else if (ts.isConditionalExpression(e)) {
      literals(e.whenTrue);
      literals(e.whenFalse);
    } else if (ts.isBinaryExpression(e)) {
      const op = e.operatorToken.kind;
      if (BOTH_SIDES.has(op)) literals(e.left);
      if (BOTH_SIDES.has(op) || RIGHT_SIDE.has(op)) literals(e.right);
    } else if (ts.isArrayLiteralExpression(e)) {
      e.elements.forEach(literals);
    } else if (ts.isAsExpression(e) || ts.isSatisfiesExpression(e) || ts.isNonNullExpression(e)) {
      literals(e.expression);
    } else if (ts.isParenthesizedExpression(e) || ts.isSpreadElement(e)) {
      literals(e.expression);
    }
  };

  const visit = (node: ts.Node) => {
    if (ts.isJsxText(node)) {
      if (isHumanText(node.text)) add(node, node.text);
    } else if (ts.isJsxExpression(node) && (ts.isJsxElement(node.parent) || ts.isJsxFragment(node.parent))) {
      literals(node.expression);
    } else if (ts.isJsxAttribute(node) && isUserFacingAttr(node.name.getText(sf)) && !isHtmlContentAttr(node, sf)) {
      const init = node.initializer;
      if (init) literals(ts.isJsxExpression(init) ? init.expression : init);
    } else if (ts.isPropertyAssignment(node) && OBJECT_KEYS.has(node.name.getText(sf).replace(/['"]/g, ""))) {
      literals(node.initializer);
    } else if (ts.isShorthandPropertyAssignment(node) && OBJECT_KEYS.has(node.name.text)) {
      follow(checker().getShorthandAssignmentValueSymbol(node));
    }
    ts.forEachChild(node, visit);
  };
  visit(sf);
  const hits = [...hitsByStart].toSorted(([a], [b]) => a - b).map(([, hit]) => hit);
  // A marker covers one string: on a line with several, it covers none, so a string that needs
  // translating cannot hide next to one that does not.
  const perLine = new Map<number, number>();
  for (const hit of hits) perLine.set(hit.line, (perLine.get(hit.line) ?? 0) + 1);
  return hits.filter((hit) => perLine.get(hit.line) !== 1 || !isMarked(hit.line));
}

/**
 * Hits in `current` that have no matching text in `base`. Matching by text (as a multiset)
 * rather than by file and line keeps strings that only moved, within or across files, out of the result.
 * Hits on unchanged lines claim base matches first, so a new copy of an existing string is reported
 * on the line the change added, not on the old copy.
 */
export function findNewHits(base: Hit[], current: Hit[], isChanged: (hit: Hit) => boolean = () => false): Hit[] {
  const remaining = new Map<string, number>();
  for (const hit of base) remaining.set(hit.text, (remaining.get(hit.text) ?? 0) + 1);
  const isNew = (hit: Hit) => {
    const left = remaining.get(hit.text) ?? 0;
    if (left === 0) return true;
    remaining.set(hit.text, left - 1);
    return false;
  };
  const added = new Set([...current.filter((hit) => !isChanged(hit)), ...current.filter(isChanged)].filter(isNew));
  return current.filter((hit) => added.has(hit));
}
