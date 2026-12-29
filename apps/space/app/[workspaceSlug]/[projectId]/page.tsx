/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { redirect } from "react-router";
import { validate as uuidValidate } from "uuid";
// plane imports
import { SitesProjectPublishService } from "@plane/services";
import type { TProjectPublishSettings } from "@plane/types";
import { SLUG_REGEX } from "@plane/utils";
// components
import { LogoSpinner } from "@/components/common/logo-spinner";
import type { Route } from "./+types/page";

const publishService = new SitesProjectPublishService();

export const clientLoader = async ({ params, request }: Route.ClientLoaderArgs) => {
  const { workspaceSlug, projectId } = params;

  // Validate required params
  if (!SLUG_REGEX.test(workspaceSlug) || !uuidValidate(projectId)) {
    throw redirect("/404");
  }

  // Extract query params from the request URL
  const url = new URL(request.url);
  const board = url.searchParams.get("board");
  const peekId = url.searchParams.get("peekId");

  let response: TProjectPublishSettings | undefined = undefined;

  try {
    response = await publishService.retrieveSettingsByProjectId(workspaceSlug, projectId);
  } catch {
    throw redirect("/404");
  }

  if (response?.entity_name === "project") {
    let redirectUrl = `/issues/${response?.anchor}`;
    const urlParams = new URLSearchParams();
    if (board) urlParams.append("board", String(board));
    if (peekId) urlParams.append("peekId", String(peekId));
    if (urlParams.toString()) redirectUrl += `?${urlParams.toString()}`;

    throw redirect(redirectUrl);
  } else {
    throw redirect("/404");
  }
};

export default function IssuesPage() {
  return (
    <div className="flex h-screen min-h-[500px] w-full items-center justify-center">
      <LogoSpinner />
    </div>
  );
}
