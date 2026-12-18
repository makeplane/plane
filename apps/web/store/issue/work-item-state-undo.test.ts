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
    const editStarted = vi.fn();
    const failedEdit = undo.runUpdate("issue", async () => {
      editStarted();
      const previous = status;
      status = "C";
      status = previous;
      throw new Error("Failed to save");
    });
    expect(editStarted).not.toHaveBeenCalled();
    finishUndo?.();
    await revert;
    await expect(failedEdit).rejects.toThrow("Failed to save");
    expect(editStarted).toHaveBeenCalledOnce();
    expect(status).toBe("A");
  });

  it("does not offer an older status change while the latest one is pending", () => {
    const undo = new WorkItemStateUndo(() => scope);
    const prior = undo.nextSequence();
    undo.offer(prior, scope, vi.fn());
    expect(undo.canUndo()).toBe(true);

    const latest = undo.nextSequence();
    undo.offer(prior, scope, vi.fn());
    expect(undo.canUndo()).toBe(false);
    undo.offer(latest, scope, vi.fn());
    expect(undo.canUndo()).toBe(true);
  });

  it("skips a queued undo if the account or workspace changes before dispatch", async () => {
    let currentScope = scope;
    const undo = new WorkItemStateUndo(() => currentScope);
    let finishEdit: (() => void) | undefined;
    const pending = new Promise<void>((resolve) => {
      finishEdit = resolve;
    });
    const edit = undo.runUpdate("issue", () => pending);
    const patch = vi.fn();
    const result = undo.runUndo("issue", scope, patch);

    currentScope = { ...scope, workspaceSlug: "other" };
    finishEdit?.();
    await edit;

    await expect(result).resolves.toBe(false);
    expect(patch).not.toHaveBeenCalled();
  });

  it("queues a property write behind undo and returns the write result", async () => {
    const undo = new WorkItemStateUndo(() => scope);
    let finishUndo: (() => void) | undefined;
    const pending = new Promise<void>((resolve) => {
      finishUndo = resolve;
    });
    const reversal = undo.runUndo("issue", scope, () => pending);
    const patchPriority = vi.fn().mockResolvedValue({ priority: "high" });
    const edit = undo.runUpdate("issue", patchPriority);

    expect(patchPriority).not.toHaveBeenCalled();
    finishUndo?.();
    await expect(reversal).resolves.toBe(true);
    await expect(edit).resolves.toEqual({ priority: "high" });
  });

  it("reports a rejected update", async () => {
    const undo = new WorkItemStateUndo(() => scope);
    undo.offer(undo.nextSequence(), scope, vi.fn().mockRejectedValue(new Error("Conflict")));

    await undo.undo();

    expect(setToast).toHaveBeenLastCalledWith({ title: "issue.state_undo.failed", type: "error" });
  });
});
