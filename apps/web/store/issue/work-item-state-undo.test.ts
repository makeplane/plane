/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { dismissToast, setToast } from "@plane/blocks/toast";
import { WorkItemStateUndo } from "./work-item-state-undo";

vi.mock("@plane/blocks/toast", () => ({ dismissToast: vi.fn(), setToast: vi.fn(() => "toast") }));
vi.mock("@plane/i18n", () => ({ i18nInstance: { t: (key: string) => key } }));

const scope = { userId: "user", workspaceSlug: "workspace" };

beforeEach(() => vi.clearAllMocks());

describe("work item status undo", () => {
  it("keeps the latest change when earlier requests finish out of order", async () => {
    const undo = new WorkItemStateUndo(() => scope);
    const previous = undo.nextSequence();
    const latest = undo.nextSequence();
    const revertLatest = vi.fn();
    const revertPrevious = vi.fn();
    undo.offer(latest, scope, revertLatest);
    undo.offer(previous, scope, revertPrevious);

    await undo.undo();

    expect(revertLatest).toHaveBeenCalledOnce();
    expect(revertPrevious).not.toHaveBeenCalled();
  });

  it("consumes the action before it starts the request", async () => {
    const undo = new WorkItemStateUndo(() => scope);
    const revert = vi.fn();
    undo.offer(undo.nextSequence(), scope, revert);

    await Promise.all([undo.undo(), undo.undo()]);

    expect(revert).toHaveBeenCalledOnce();
    expect(undo.canUndo()).toBe(false);
    expect(dismissToast).toHaveBeenCalledWith("toast");
  });

  it.each([{ userId: "other" }, { workspaceSlug: "other" }])(
    "isolates actions when scope changes to %o",
    async (change) => {
      let currentScope = scope;
      const undo = new WorkItemStateUndo(() => currentScope);
      const revert = vi.fn();
      undo.offer(undo.nextSequence(), scope, revert);

      currentScope = { ...scope, ...change };
      expect(undo.canUndo()).toBe(false);
      await undo.undo();
      expect(revert).not.toHaveBeenCalled();
    }
  );

  it("applies a later edit after the undo settles", async () => {
    const undo = new WorkItemStateUndo(() => scope);
    let status = "B";
    let finishUndo: (() => void) | undefined;
    const pendingUndo = new Promise<void>((resolve) => {
      finishUndo = resolve;
    });
    const revert = undo.runUpdate("issue", async () => {
      await pendingUndo;
      status = "A";
    });
    const failedEdit = undo.runUpdate("issue", async () => {
      const previous = status;
      status = "C";
      status = previous;
      throw new Error("Failed to save");
    });
    expect(status).toBe("B");
    finishUndo?.();
    await revert;
    await expect(failedEdit).rejects.toThrow("Failed to save");
    expect(status).toBe("A");
  });

  it("reports a rejected update", async () => {
    const undo = new WorkItemStateUndo(() => scope);
    undo.offer(undo.nextSequence(), scope, vi.fn().mockRejectedValue(new Error("Conflict")));

    await undo.undo();

    expect(setToast).toHaveBeenLastCalledWith({ title: "issue.state_undo.failed", type: "error" });
  });
});
