/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { AIAssistantService } from "@plane/services";

export const aiAssistantService = new AIAssistantService();

/** A refusal's code, when the API gave one. */
export const refusalCode = (error: unknown): string => {
  // no reply at all: the network, not the server
  if (error === undefined) return "offline";
  const code = (error as { code?: unknown }).code;
  return typeof code === "string" ? code : "internal";
};

const KNOWN_ERRORS = new Set([
  "quota",
  "busy",
  "model",
  "too_long",
  "forbidden",
  "internal",
  "not_configured",
  "not_available",
  "still_answering",
  "too_many_running",
  "message_too_long",
  "already_decided",
  "expired",
  "model_not_allowed",
  "mode_not_allowed",
  "skill_not_allowed",
  "offline",
]);

export const errorKey = (code: string) => `assistant.errors.${KNOWN_ERRORS.has(code) ? code : "internal"}`;

/**
 * Turns the work item keys of the user's own projects in an answer into links. A project key may be
 * written in any script, so the known keys are matched rather than a pattern of letters.
 */
export const linkWorkItems = (text: string, workspaceSlug: string, projectKeys: string[]): string => {
  if (projectKeys.length === 0) return text;
  const known = projectKeys.map((key) => key.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|");
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}_/\\[-])(?:${known})-\\d{1,7}(?![\\p{L}\\p{N}_/\\]-])`, "giu");
  return text.replace(pattern, (key) => `[${key}](/${workspaceSlug}/browse/${encodeURIComponent(key.toUpperCase())}/)`);
};
