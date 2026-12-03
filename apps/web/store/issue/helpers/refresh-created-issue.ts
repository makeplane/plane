/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { isEqual, pick } from "lodash-es";
// types
import type { TIssue } from "@plane/types";

// Waits between checks. A webhook automation usually answers in about a second, an AI one can take longer.
const REFRESH_DELAYS_MS = [1500, 3000, 6000, 10000];

// Fields an automation may fill in right after the work item is created.
const AUTOMATED_FIELDS = ["priority", "label_ids", "assignee_ids"] as const;

type TRefreshCreatedIssueParams = {
  getLocalIssue: () => TIssue | undefined;
  fetchIssue: () => Promise<TIssue | undefined>;
  applyChanges: (changes: Partial<TIssue>, issueBeforeUpdate: TIssue) => void;
  delays?: number[];
};

/**
 * @description Webhook automations (triage, assignment) update a work item moments after it is created, when the
 * page already shows it. This checks the server a few times and applies the first change it finds. It stops if the
 * user edits those fields or deletes the work item in the meantime, so it never overwrites their change.
 */
export const refreshCreatedIssue = async (params: TRefreshCreatedIssueParams): Promise<void> => {
  const { getLocalIssue, fetchIssue, applyChanges, delays = REFRESH_DELAYS_MS } = params;
  const initialValues = pick(getLocalIssue(), AUTOMATED_FIELDS);

  for (const delay of delays) {
    // checks are sequential on purpose
    // oxlint-disable-next-line no-await-in-loop
    await new Promise((resolve) => setTimeout(resolve, delay));
    // oxlint-disable-next-line no-await-in-loop
    const serverIssue = await fetchIssue().catch(() => undefined);

    // read the local work item after the request, the user may have changed it while waiting
    const localIssue = getLocalIssue();
    if (!localIssue || !isEqual(pick(localIssue, AUTOMATED_FIELDS), initialValues)) return;
    if (!serverIssue) continue;

    const changes = pick(serverIssue, AUTOMATED_FIELDS);
    if (isEqual(changes, initialValues)) continue;

    applyChanges({ ...changes, updated_at: serverIssue.updated_at }, { ...localIssue });
    return;
  }
};
