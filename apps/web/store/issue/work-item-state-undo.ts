/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { action, makeObservable, observable } from "mobx";
import { dismissToast, setToast } from "@plane/blocks/toast";
import { i18nInstance } from "@plane/i18n";

type Scope = { userId: string | undefined; workspaceSlug: string | undefined };

type Entry = {
  sequence: number;
  scope: Scope;
  toastId: string;
  revert: () => Promise<void | boolean>;
};

export class WorkItemStateUndo {
  private readonly pendingUpdates = new Map<string, Promise<void>>();
  private sequence = 0;
  private entry: Entry | undefined;

  constructor(private readonly getScope: () => Scope) {
    makeObservable<this, "entry">(this, {
      entry: observable.ref,
      nextSequence: action,
      offer: action,
      undo: action,
    });
  }

  async runUpdate<T>(issueId: string, update: () => Promise<T>): Promise<T> {
    const previous = this.pendingUpdates.get(issueId);
    const result = previous ? previous.then(update) : update();
    const settled = result.then(
      () => undefined,
      () => undefined
    );
    this.pendingUpdates.set(issueId, settled);
    try {
      return await result;
    } finally {
      if (this.pendingUpdates.get(issueId) === settled) this.pendingUpdates.delete(issueId);
    }
  }

  async runUndo(issueId: string, scope: Scope, update: () => Promise<void>) {
    let applied = false;
    await this.runUpdate(issueId, async () => {
      const current = this.getScope();
      if (current.userId !== scope.userId || current.workspaceSlug !== scope.workspaceSlug) return;
      await update();
      applied = true;
    });
    return applied;
  }

  nextSequence() {
    if (this.entry) {
      dismissToast(this.entry.toastId);
      this.entry = undefined;
    }
    return ++this.sequence;
  }

  canUndo(scope = this.getScope()) {
    return Boolean(
      scope.userId &&
      scope.workspaceSlug &&
      this.entry?.scope.userId === scope.userId &&
      this.entry.scope.workspaceSlug === scope.workspaceSlug
    );
  }

  offer(sequence: number, scope: Scope, revert: Entry["revert"]) {
    const current = this.getScope();
    if (sequence !== this.sequence || current.userId !== scope.userId || current.workspaceSlug !== scope.workspaceSlug)
      return;

    if (this.entry) dismissToast(this.entry.toastId);
    const toastId = setToast({
      type: "success",
      title: i18nInstance.t("issue.state_undo.changed"),
      actionItems: [{ label: i18nInstance.t("issue.state_undo.undo"), onClick: () => void this.undo(sequence) }],
    });
    this.entry = { sequence, scope, toastId, revert };
  }

  async undo(sequence = this.entry?.sequence) {
    const entry = this.entry;
    if (!entry || entry.sequence !== sequence) return;
    this.entry = undefined;
    dismissToast(entry.toastId);
    const current = this.getScope();
    try {
      if (entry.scope.userId !== current.userId || entry.scope.workspaceSlug !== current.workspaceSlug) return;
      if ((await entry.revert()) === false) return;
      setToast({ type: "success", title: i18nInstance.t("issue.state_undo.reverted") });
    } catch {
      setToast({ type: "error", title: i18nInstance.t("issue.state_undo.failed") });
    }
  }
}
