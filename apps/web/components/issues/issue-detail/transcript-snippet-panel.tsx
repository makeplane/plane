/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
// plane imports
import { API_BASE_URL } from "@plane/constants";
// services
import { APIService } from "@/services/api.service";

type TTranscriptLink = {
  room_name: string;
  line_index: number;
};

type TTranscriptSnippet = {
  lines: Array<{ role?: string; name?: string; content?: unknown }>;
  highlighted_offset: number;
};

/** Pulls the `kipps-transcript-link` JSON payload out of an Issue's raw
 * description HTML, if this task was created from a transcript comment.
 *
 * The payload is written inside a `<pre data-fence="...">` tag, but Plane's
 * editor strips unrecognized attributes like `data-fence`, and wraps the
 * text node in a `<code>` child, once it re-saves the description through
 * the rich text editor — so this scans every `<pre>` block's text content
 * (ignoring any nested tags) for valid JSON shaped like our payload,
 * instead of relying on a fixed attribute or tag structure. */
function parseTranscriptLink(descriptionHtml: string | undefined): TTranscriptLink | null {
  if (!descriptionHtml) return null;
  const preBlocks = descriptionHtml.matchAll(/<pre[^>]*>(.*?)<\/pre>/gs);
  for (const match of preBlocks) {
    const innerText = match[1].replace(/<[^>]*>/g, "");
    try {
      const decoded = innerText
        .replace(/&quot;/g, '"')
        .replace(/&amp;/g, "&")
        .replace(/&#39;/g, "'");
      const payload = JSON.parse(decoded);
      if (typeof payload.room_name === "string" && typeof payload.line_index === "number") {
        return payload;
      }
    } catch {
      // Not our payload, or malformed — keep looking at other <pre> blocks.
    }
  }
  return null;
}

class KippsTranscriptService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async getSnippet(roomName: string, lineIndex: number): Promise<TTranscriptSnippet> {
    return this.get("/api/kipps-transcript-snippet/", {
      params: { room_name: roomName, line_index: lineIndex },
    }).then((response) => response?.data);
  }
}
const kippsTranscriptService = new KippsTranscriptService();

type Props = {
  descriptionHtml: string | undefined;
};

export function TranscriptSnippetPanel(props: Props) {
  const { descriptionHtml } = props;
  const [snippet, setSnippet] = useState<TTranscriptSnippet | null>(null);
  const [state, setState] = useState<"idle" | "loading" | "loaded" | "error">("idle");

  const link = parseTranscriptLink(descriptionHtml);

  useEffect(() => {
    if (!link) return;
    setState("loading");
    kippsTranscriptService
      .getSnippet(link.room_name, link.line_index)
      .then((data) => {
        setSnippet(data);
        setState("loaded");
      })
      .catch(() => setState("error"));
    // Re-fetch only when the underlying link target changes, not on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [link?.room_name, link?.line_index]);

  if (!link) return null;

  return (
    <div className="flex flex-col gap-2 rounded-md border border-tertiary bg-surface-1 p-3">
      <span className="text-body-xs-medium text-tertiary">Transcript</span>
      {state === "loading" && <span className="text-body-xs-regular text-tertiary">Loading transcript...</span>}
      {state === "error" && (
        <span className="text-body-xs-regular text-tertiary">Could not load the transcript from Kipps.</span>
      )}
      {state === "loaded" && snippet && (
        <ul className="flex flex-col gap-1">
          {snippet.lines.map((line, i) => (
            <li
              key={i}
              className={`text-body-xs-regular ${
                i === snippet.highlighted_offset ? "rounded bg-surface-3 px-1.5 py-1 font-medium" : "px-1.5"
              }`}
            >
              <span className="text-tertiary">{line.role || line.name || "unknown"}: </span>
              <span>{typeof line.content === "string" ? line.content : JSON.stringify(line.content)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
