/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * The words of a sticky as plain lines, for a small tile that cannot show formatting: each
 * paragraph, list item and heading on its own line. Scripts and styles are dropped, so nothing in
 * the sticky's HTML can reach the page.
 */
export const stickyPreviewText = (html: string | undefined): string => {
  if (!html) return "";
  const doc = new DOMParser().parseFromString(html, "text/html");
  doc.querySelectorAll("script, style").forEach((node) => node.remove());
  doc.querySelectorAll("br").forEach((lineBreak) => lineBreak.replaceWith("\n"));
  doc.querySelectorAll("p, li, h1, h2, h3, h4, h5, h6, blockquote, pre, div").forEach((block) => block.append("\n"));
  return (doc.body.textContent ?? "").replace(/\n+/g, "\n").trim();
};
