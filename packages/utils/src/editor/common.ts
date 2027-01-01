/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { validate as uuidValidate } from "uuid";
// local imports
import { getFileURL } from "../file";

type TEditorSrcArgs = {
  assetId: string;
  projectId?: string;
  workspaceSlug: string;
};

/**
 * @description an editor file node's `src` is stored document content, so it may be used
 * in an API path only when it is a plain asset id
 * @param {string} assetId
 */
export const isValidAssetId = (assetId: string): boolean => uuidValidate(assetId);

/**
 * @description generate the file source using assetId
 * @param {TEditorSrcArgs} args
 */
export const getEditorAssetSrc = (args: TEditorSrcArgs): string | undefined => {
  const { assetId, projectId, workspaceSlug } = args;
  if (!isValidAssetId(assetId)) return undefined;
  let url: string | undefined = "";
  if (projectId) {
    url = getFileURL(
      `/api/assets/v2/workspaces/${workspaceSlug}/projects/${projectId}/${encodeURIComponent(assetId)}/`
    );
  } else {
    url = getFileURL(`/api/assets/v2/workspaces/${workspaceSlug}/${encodeURIComponent(assetId)}/`);
  }
  return url;
};

/**
 * @description generate the file source using assetId
 * @param {TEditorSrcArgs} args
 */
export const getEditorAssetDownloadSrc = (args: TEditorSrcArgs): string | undefined => {
  const { assetId, projectId, workspaceSlug } = args;
  if (!isValidAssetId(assetId)) return undefined;
  let url: string | undefined = "";
  if (projectId) {
    url = getFileURL(
      `/api/assets/v2/workspaces/${workspaceSlug}/projects/${projectId}/download/${encodeURIComponent(assetId)}/`
    );
  } else {
    url = getFileURL(`/api/assets/v2/workspaces/${workspaceSlug}/download/${encodeURIComponent(assetId)}/`);
  }
  return url;
};

/**
 * @description get the asset id from an absolute v2 asset URL. An image copied from a rendered editor
 * keeps its resolved `/api/assets/v2/.../<assetId>/` URL as src, so it must be restored through the v2
 * restore endpoint (by asset id), not the legacy one.
 * @param {string} src
 * @returns {string | undefined} the asset id, or undefined unless src is a v2 asset URL ending in a valid asset id
 */
export const getAssetIdFromEditorV2AssetUrl = (src: string | undefined): string | undefined => {
  if (!src || !/^https?:\/\//i.test(src)) return undefined;
  let url: URL;
  try {
    url = new URL(src);
  } catch {
    return undefined;
  }
  if (!/^\/api\/(?:public\/)?assets\/v2\//.test(url.pathname)) return undefined;
  const assetId = url.pathname.replace(/\/$/, "").split("/").pop() ?? "";
  return isValidAssetId(assetId) ? assetId : undefined;
};

export const getTextContent = (jsx: React.ReactNode | null | undefined): string => {
  if (!jsx) return "";

  const div = document.createElement("div");
  div.innerHTML = jsx.toString();
  return div.textContent?.trim() ?? "";
};

export const isEditorEmpty = (description: string | undefined): boolean =>
  !description ||
  description === "<p></p>" ||
  description === `<p class="editor-paragraph-block"></p>` ||
  description.trim() === "";

export enum CORE_EXTENSIONS {
  BLOCKQUOTE = "blockquote",
  BOLD = "bold",
  BULLET_LIST = "bulletList",
  CALLOUT = "calloutComponent",
  CHARACTER_COUNT = "characterCount",
  CODE_BLOCK = "codeBlock",
  CODE_INLINE = "code",
  CUSTOM_COLOR = "customColor",
  CUSTOM_IMAGE = "imageComponent",
  CUSTOM_LINK = "link",
  DOCUMENT = "doc",
  DROP_CURSOR = "dropCursor",
  ENTER_KEY = "enterKey",
  GAP_CURSOR = "gapCursor",
  HARD_BREAK = "hardBreak",
  HEADING = "heading",
  HEADINGS_LIST = "headingsList",
  HISTORY = "history",
  HORIZONTAL_RULE = "horizontalRule",
  IMAGE = "image",
  ITALIC = "italic",
  LIST_ITEM = "listItem",
  MARKDOWN_CLIPBOARD = "markdownClipboard",
  MENTION = "mention",
  ORDERED_LIST = "orderedList",
  PARAGRAPH = "paragraph",
  PLACEHOLDER = "placeholder",
  SIDE_MENU = "editorSideMenu",
  SLASH_COMMANDS = "slash-command",
  STRIKETHROUGH = "strike",
  TABLE = "table",
  TABLE_CELL = "tableCell",
  TABLE_HEADER = "tableHeader",
  TABLE_ROW = "tableRow",
  TASK_ITEM = "taskItem",
  TASK_LIST = "taskList",
  TEXT_ALIGN = "textAlign",
  TEXT_STYLE = "textStyle",
  TYPOGRAPHY = "typography",
  UNDERLINE = "underline",
  UTILITY = "utility",
  WORK_ITEM_EMBED = "issue-embed-component",
  EMOJI = "emoji",
}

export enum ADDITIONAL_EXTENSIONS {}
