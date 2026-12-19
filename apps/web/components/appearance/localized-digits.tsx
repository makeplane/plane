/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { digitsForLanguage, localizeDigits } from "@/helpers/localize-digits";

/** What a person types, code, and anything that asked not to be translated keep their own digits. */
const KEEPS_DIGITS =
  'script, style, textarea, input, code, pre, [contenteditable=""], [contenteditable="true"], .ProseMirror, [translate="no"], [data-latin-digits]';

const SHOW_TEXT = 4; // NodeFilter.SHOW_TEXT

function localizeTextNode(node: Node, language: string) {
  const text = node.nodeValue;
  if (!text || !/[0-9]/.test(text)) return;
  if (node.parentElement?.closest(KEEPS_DIGITS)) return;
  node.nodeValue = localizeDigits(text, language);
}

function localizeTree(root: Node, language: string) {
  if (root.nodeType === Node.TEXT_NODE) return localizeTextNode(root, language);
  const walker = document.createTreeWalker(root, SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) localizeTextNode(node, language);
}

/**
 * Writes the numbers of every page in Persian or Arabic script when the interface is in that
 * language, whatever part of the app produced them. The numbers stay Latin in the data and in what
 * is copied; only the text on screen changes. Renders nothing.
 */
export function LocalizedDigits() {
  useEffect(() => {
    let observer: MutationObserver | undefined;

    const start = () => {
      observer?.disconnect();
      const language = document.documentElement.lang;
      if (!digitsForLanguage(language)) return;
      localizeTree(document.body, language);
      observer = new MutationObserver((records) => {
        for (const record of records) {
          if (record.type === "characterData") localizeTextNode(record.target, language);
          else record.addedNodes.forEach((added) => localizeTree(added, language));
        }
      });
      observer.observe(document.body, { subtree: true, childList: true, characterData: true });
    };

    start();
    // the language is on the root element and changes with the user's choice
    const languageWatcher = new MutationObserver(start);
    languageWatcher.observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
    return () => {
      observer?.disconnect();
      languageWatcher.disconnect();
    };
  }, []);

  return null;
}
