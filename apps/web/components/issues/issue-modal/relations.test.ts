/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it, vi } from "vitest";
import { addPendingIssueRelations, savePendingIssueRelations } from "./relations";
import type { TPendingIssueRelation } from "./relations";

const first = { id: "first", name: "Platform", project__identifier: "PLAT", sequence_id: 1 };
const second = { id: "second", name: "Operations", project__identifier: "OPS", sequence_id: 12 };

describe("pending work item relations", () => {
  it("keeps cross-project selections and prevents duplicates across relation types", () => {
    const current: TPendingIssueRelation[] = [{ relationType: "blocking", issue: first }];
    expect(addPendingIssueRelations(current, "blocked_by", [first, second, second])).toEqual([
      ...current,
      { relationType: "blocked_by", issue: second },
    ]);
    expect(current).toHaveLength(1);
  });

  it("does not send requests without selected relations", async () => {
    const create = vi.fn();
    expect(await savePendingIssueRelations([], create)).toEqual([]);
    expect(create).not.toHaveBeenCalled();
  });

  it("batches selections of the same type", async () => {
    const create = vi.fn().mockResolvedValue([first, second]);
    const relations = addPendingIssueRelations([], "relates_to", [first, second]);
    expect(await savePendingIssueRelations(relations, create)).toEqual([]);
    expect(create).toHaveBeenCalledExactlyOnceWith("relates_to", ["first", "second"]);
  });

  it("reports only failed types while allowing the remaining types to save", async () => {
    const relations: TPendingIssueRelation[] = [
      { relationType: "blocked_by", issue: first },
      { relationType: "duplicate", issue: second },
    ];
    const create = vi.fn().mockRejectedValueOnce(new Error("Offline")).mockResolvedValueOnce([second]);
    expect(await savePendingIssueRelations(relations, create)).toEqual([relations[0]]);
    expect(create).toHaveBeenCalledWith("duplicate", ["second"]);
  });

  it("reports work items omitted from a successful API response", async () => {
    const relations = addPendingIssueRelations([], "blocking", [first, second]);
    expect(await savePendingIssueRelations(relations, vi.fn().mockResolvedValue([first]))).toEqual([
      { relationType: "blocking", issue: second },
    ]);
  });
});
