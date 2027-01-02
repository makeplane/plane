/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// - Parses TipTap/ProseMirror HTML fragments
// - Removes <u> tags (Markdown has no underline)
// - Adds a space after checkbox inputs for correct GFM task list rendering
// - Converts to Markdown using rehype→remark, GFM, and remark-stringify

import type { Element as HASTElement, ElementContent, Parent as HASTParent } from "hast";
import type { Parent as MDASTParent, Text as MDASTText } from "mdast";
import rehypeParse from "rehype-parse";
import rehypeRemark from "rehype-remark";
import remarkGfm from "remark-gfm";
import remarkStringify from "remark-stringify";
import { unified } from "unified";
// local imports
import { parseCustomComponents } from "./custom-components-handler";
import { parseMarks } from "./marks-handler";
import type { TCustomComponentsMetaData } from "./types";

// Rehype plugin to handle TipTap task lists and convert them to GFM-compatible format
// TipTap structure: <li data-type="taskItem"><label><input><span></span></label><div><p>text</p></div></li>
// We need: <li><input> text (with space after checkbox for proper GFM rendering)
function addSpacesToCheckboxes() {
  return (tree: HASTParent) => {
    const helper = (node: HASTParent): void => {
      if (!Array.isArray(node.children) || node.children.length === 0) return;

      for (let i = 0; i < node.children.length; i++) {
        const child = node.children[i];

        // Check if this is a task list item
        if (
          child &&
          child.type === "element" &&
          child.tagName === "li" &&
          child.properties &&
          child.properties["data-type"] === "taskItem"
        ) {
          const liElement = child;

          // Find the label and div elements
          const label = liElement.children?.find((c) => c.type === "element" && c.tagName === "label") as
            | HASTElement
            | undefined;

          const contentDiv = liElement.children?.find((c) => c.type === "element" && c.tagName === "div") as
            | HASTElement
            | undefined;

          if (label && contentDiv) {
            // Find the checkbox input
            const checkbox = label.children?.find(
              (c) => c.type === "element" && c.tagName === "input" && c.properties?.type === "checkbox"
            ) as HASTElement | undefined;

            if (checkbox) {
              // Extract text content from the div, unwrapping any paragraph tags
              const textContent: ElementContent[] = [];
              if (contentDiv.children) {
                for (const child of contentDiv.children) {
                  if (child.type === "element" && child.tagName === "p") {
                    // Unwrap paragraph - add its children directly
                    const pElement = child;
                    if (pElement.children) {
                      textContent.push(...pElement.children);
                    }
                  } else {
                    // Keep other elements as-is
                    textContent.push(child);
                  }
                }
              }

              // Flatten the structure: move checkbox and content to be direct children of li
              liElement.children = [
                checkbox,
                { type: "text", value: " " }, // Add space after checkbox
                ...textContent,
              ];
            }
          }
        } else if (child && child.type === "element") {
          helper(child);
        }
      }
    };

    helper(tree);
  };
}

type TArgs = {
  description_html: string;
  metaData: TCustomComponentsMetaData;
  name?: string;
};

/**
 * Sanitizes a string by escaping HTML entities to prevent XSS attacks
 * @param str - The string to sanitize
 * @returns The sanitized string with escaped HTML entities
 */
function sanitizeHTML(str: string): string {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#x27;");
}

// Escape raw pipes inside table cells so they are not parsed as column separators.
// Runs on the MDAST after HAST conversion so split inline wrappers have already
// merged into contiguous text nodes; inline code nodes are left for the serializer.
function escapeTablePipes() {
  return (tree: MDASTParent) => {
    const escapeText = (value: string): string => {
      const parts: string[] = [];
      let backslashes = 0;

      for (const char of value) {
        if (char === "\\") {
          backslashes += 1;
          continue;
        }

        if (char === "|") {
          // Emit 2n + 1 backslashes so Markdown still sees an escaped pipe after
          // consuming pairs of backslashes as literal backslashes.
          parts.push("\\".repeat(backslashes * 2 + 1), "|");
          backslashes = 0;
          continue;
        }

        if (backslashes > 0) {
          parts.push("\\".repeat(backslashes));
          backslashes = 0;
        }
        parts.push(char);
      }

      if (backslashes > 0) {
        parts.push("\\".repeat(backslashes));
      }

      return parts.join("");
    };

    const escapeCell = (parent: MDASTParent): void => {
      let pendingTexts: MDASTText[] = [];

      const flushTexts = (): void => {
        if (pendingTexts.length === 0) return;

        const combined = pendingTexts.map((text) => text.value).join("");
        pendingTexts[0].value = escapeText(combined);
        for (let i = 1; i < pendingTexts.length; i++) {
          pendingTexts[i].value = "";
        }
        pendingTexts = [];
      };

      for (const child of parent.children) {
        if (child.type === "text") {
          pendingTexts.push(child as MDASTText);
          continue;
        }

        flushTexts();
        if ("children" in child && Array.isArray(child.children)) {
          escapeCell(child as MDASTParent);
        }
      }

      flushTexts();
    };

    const visit = (node: MDASTParent): void => {
      for (const child of node.children) {
        if (child.type === "tableCell") {
          escapeCell(child as MDASTParent);
        } else if ("children" in child && Array.isArray(child.children)) {
          visit(child as MDASTParent);
        }
      }
    };

    visit(tree);
  };
}

export function convertHTMLToMarkdown(args: TArgs): string {
  const { description_html, metaData, name } = args;

  let updatedDescriptionHtml = description_html;
  if (name) {
    const sanitizedName = sanitizeHTML(name);
    updatedDescriptionHtml = `<h1>${sanitizedName}</h1>\n\n${description_html}`;
  }

  const result = unified()
    .use(rehypeParse, { fragment: true })
    .use(addSpacesToCheckboxes)
    .use(rehypeRemark, {
      handlers: {
        ...parseCustomComponents({
          metaData,
        }),
        ...parseMarks,
      },
    })
    .use(escapeTablePipes)
    .use(remarkGfm)
    .use(remarkStringify, {
      handlers: {
        text: (node: { value: string }): string => node.value,
      },
    })
    .processSync(updatedDescriptionHtml);

  const markdown = String(result.value ?? result);

  return markdown;
}
