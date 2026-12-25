/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import Link from "next/link";
import ReactMarkdown from "react-markdown";
// local imports
import { linkWorkItems } from "./shared";

/**
 * The model's text. It can be steered by what people wrote in work items, so it may not load
 * anything by itself (no images) and may only link inside the application.
 */
type TProps = { text: string; workspaceSlug: string; projectKeys: string[] };

export function AssistantAnswer({ text, workspaceSlug, projectKeys }: TProps) {
  return (
    <div
      dir="auto"
      className="flex flex-col gap-2 text-body-sm-regular break-words text-primary [&_ol]:list-decimal [&_ol]:ps-5 [&_pre]:overflow-x-auto [&_ul]:list-disc [&_ul]:ps-5"
    >
      <ReactMarkdown
        disallowedElements={["img"]}
        components={{
          a: ({ href, children }) =>
            href?.startsWith("/") && !href.startsWith("//") ? (
              <Link href={href} className="text-accent-primary underline">
                {children}
              </Link>
            ) : (
              <span>
                {children} ({href})
              </span>
            ),
        }}
      >
        {linkWorkItems(text, workspaceSlug, projectKeys)}
      </ReactMarkdown>
    </div>
  );
}
