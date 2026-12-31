/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { expect, it, vi } from "vitest";
import { SitesCycleService } from "./cycle/sites-cycle.service";
import { SitesFileService } from "./file/sites-file.service";
import { SitesIssueService } from "./issue/sites-issue.service";
import { SitesLabelService } from "./label/sites-label.service";
import { SitesModuleService } from "./module/sites-module.service";
import { SitesProjectPublishService } from "./project/sites-publish.service";
import { SitesStateService } from "./state/sites-state.service";
import { SitesMemberService } from "./user/sites-member.service";

const RAW = "a/b?c#d";
const SEGMENT = "a%2Fb%3Fc%23d";
const BOARD = `/api/public/anchor/${SEGMENT}`;
const ISSUE = `${BOARD}/issues/${SEGMENT}`;
const ASSETS = `/api/public/assets/v2/anchor/${SEGMENT}`;

const issue = new SitesIssueService();
const publish = new SitesProjectPublishService();
const file = new SitesFileService();
const services = [
  issue,
  publish,
  file,
  new SitesCycleService(),
  new SitesLabelService(),
  new SitesModuleService(),
  new SitesStateService(),
  new SitesMemberService(),
] as const;
const [, , , cycle, label, module, state, member] = services;

const requestedPaths = async (call: () => Promise<unknown>) => {
  const paths: string[] = [];
  const respond = (url: string) => {
    paths.push(url);
    return Promise.resolve({ data: { asset_id: RAW, upload_data: { url: "", fields: {} } } }) as never;
  };
  for (const service of services)
    for (const method of ["get", "post", "patch", "delete"] as const)
      vi.spyOn(service, method).mockImplementation(respond);
  vi.spyOn(file.fileUploadService, "uploadFile").mockResolvedValue(undefined);
  await call();
  vi.restoreAllMocks();
  return paths;
};

it.each<[string, () => Promise<unknown>, string[]]>([
  ["issue.list", () => issue.list(RAW, {}), [`${BOARD}/issues/`]],
  ["issue.retrieve", () => issue.retrieve(RAW, RAW), [`${ISSUE}/`]],
  ["issue.listVotes", () => issue.listVotes(RAW, RAW), [`${ISSUE}/votes/`]],
  ["issue.addVote", () => issue.addVote(RAW, RAW, {}), [`${ISSUE}/votes/`]],
  ["issue.removeVote", () => issue.removeVote(RAW, RAW), [`${ISSUE}/votes/`]],
  ["issue.listReactions", () => issue.listReactions(RAW, RAW), [`${ISSUE}/reactions/`]],
  ["issue.addReaction", () => issue.addReaction(RAW, RAW, {}), [`${ISSUE}/reactions/`]],
  ["issue.removeReaction", () => issue.removeReaction(RAW, RAW, RAW), [`${ISSUE}/reactions/${SEGMENT}/`]],
  ["issue.listComments", () => issue.listComments(RAW, RAW), [`${ISSUE}/comments/`]],
  ["issue.addComment", () => issue.addComment(RAW, RAW, {}), [`${ISSUE}/comments/`]],
  ["issue.updateComment", () => issue.updateComment(RAW, RAW, RAW, {}), [`${ISSUE}/comments/${SEGMENT}/`]],
  ["issue.removeComment", () => issue.removeComment(RAW, RAW, RAW), [`${ISSUE}/comments/${SEGMENT}/`]],
  [
    "issue.addCommentReaction",
    () => issue.addCommentReaction(RAW, RAW, { reaction: "128512" }),
    [`${BOARD}/comments/${SEGMENT}/reactions/`],
  ],
  [
    "issue.removeCommentReaction",
    () => issue.removeCommentReaction(RAW, RAW, RAW),
    [`${BOARD}/comments/${SEGMENT}/reactions/${SEGMENT}/`],
  ],
  ["publish.retrieveSettingsByAnchor", () => publish.retrieveSettingsByAnchor(RAW), [`${BOARD}/settings/`]],
  [
    "publish.retrieveSettingsByProjectId",
    () => publish.retrieveSettingsByProjectId(RAW, RAW),
    [`/api/public/workspaces/${SEGMENT}/projects/${SEGMENT}/anchor/`],
  ],
  ["cycle.list", () => cycle.list(RAW), [`${BOARD}/cycles/`]],
  ["label.list", () => label.list(RAW), [`${BOARD}/labels/`]],
  ["module.list", () => module.list(RAW), [`${BOARD}/modules/`]],
  ["state.list", () => state.list(RAW), [`${BOARD}/states/`]],
  ["member.list", () => member.list(RAW), [`${BOARD}/members/`]],
  [
    "file.updateBulkAssetsUploadStatus",
    () => file.updateBulkAssetsUploadStatus(RAW, RAW, { asset_ids: [] }),
    [`${ASSETS}/${SEGMENT}/bulk/`],
  ],
  [
    "file.uploadAsset",
    () => file.uploadAsset(RAW, {} as never, new File(["text"], "notes.txt")),
    [`${ASSETS}/`, `${ASSETS}/${SEGMENT}/`],
  ],
  ["file.restoreNewAsset", () => file.restoreNewAsset(RAW, "asset-id"), [`${ASSETS}/restore/asset-id/`]],
])("%s keeps each id in its own path segment", async (_name, call, expected) => {
  expect(await requestedPaths(call)).toEqual(expected);
});

it("leaves board anchors, ids and reaction codes unchanged", async () => {
  const anchor = "0123456789abcdef0123456789abcdef";
  const id = "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b";
  expect(await requestedPaths(() => issue.removeReaction(anchor, id, "128104-8205-128187"))).toEqual([
    `/api/public/anchor/${anchor}/issues/${id}/reactions/128104-8205-128187/`,
  ]);
});
