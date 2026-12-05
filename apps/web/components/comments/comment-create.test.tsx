/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useImperativeHandle, useState } from "react";
import type { Ref } from "react";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { TCommentsOperations } from "@plane/types";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CommentCreate } from "./comment-create";

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: () => "Comment" }) }));
vi.mock("@/hooks/store/use-workspace", () => ({
  useWorkspace: () => ({ getWorkspaceBySlug: () => ({ id: "workspace" }) }),
}));
vi.mock("@/components/editor/lite-text/toolbar", () => ({ IssueCommentToolbar: () => null }));
vi.mock("@/components/editor/lite-text", () => ({
  LiteTextEditor: ({
    ref,
    initialValue,
    onChange,
    handleEditorReady,
  }: {
    ref: Ref<{ clearEditor: () => void; isEditorReadyToDiscard: () => boolean }>;
    initialValue: string;
    onChange: (json: null, html: string) => void;
    handleEditorReady: (ready: boolean) => void;
  }) => {
    const [html, setHTML] = useState(initialValue);
    useImperativeHandle(ref, () => ({
      clearEditor: () => setHTML("<p></p>"),
      isEditorReadyToDiscard: () => true,
    }));
    useEffect(() => handleEditorReady(true), [handleEditorReady]);
    return (
      <textarea
        aria-label="Comment draft"
        value={html}
        onChange={(event) => {
          setHTML(event.target.value);
          onChange(null, event.target.value);
        }}
      />
    );
  },
}));
const { bindProjectAssets } = vi.hoisted(() => ({ bindProjectAssets: vi.fn() }));
vi.mock("@/services/file.service", () => ({
  FileService: class {
    updateBulkProjectAssetsUploadStatus = bindProjectAssets;
  },
}));

const DRAFT_KEY = "plane:work-item-comment-draft:user:workspace:project:issue";

function commentComposer(createComment: TCommentsOperations["createComment"] = vi.fn(), draftKey = DRAFT_KEY) {
  const operations = {
    createComment,
    copyCommentLink: vi.fn(),
    updateComment: vi.fn(),
    removeComment: vi.fn(),
    uploadCommentAsset: vi.fn(),
    duplicateCommentAsset: vi.fn(),
    addCommentReaction: vi.fn(),
    deleteCommentReaction: vi.fn(),
    react: vi.fn(),
    reactionIds: vi.fn(),
    userReactions: vi.fn(),
    getReactionUsers: vi.fn(),
  } satisfies TCommentsOperations;
  return (
    <CommentCreate
      workspaceSlug="workspace"
      projectId="project"
      entityId="issue"
      draftKey={draftKey}
      activityOperations={operations}
    />
  );
}

const mountComposer = (...args: Parameters<typeof commentComposer>) => render(commentComposer(...args));

const editor = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Comment draft" });
const typeComment = (value: string) => fireEvent.change(editor(), { target: { value } });
const postComment = () =>
  act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Comment" }));
  });

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe("unsent work item comments", () => {
  it("restores formatted text after leaving before the debounce expires", () => {
    const html = "<p>An <strong>unsent</strong> comment</p>";
    const composer = mountComposer();
    typeComment(html);
    expect(window.localStorage.getItem(DRAFT_KEY)).toBeNull();
    composer.unmount();

    mountComposer();
    expect(editor().value).toBe(html);
  });

  it("restores the latest draft when the composer is replaced in a single render", () => {
    const view = render(<section>{commentComposer()}</section>);
    const html = "<p>Draft in a different view</p>";
    typeComment(html);
    view.rerender(<main>{commentComposer()}</main>);
    expect(editor().value).toBe(html);
  });

  it("flushes on page exit and keeps the draft scoped to its composer", () => {
    const composer = mountComposer();
    typeComment("<p>Private draft</p>");
    window.dispatchEvent(new Event("pagehide"));
    expect(window.localStorage.getItem(DRAFT_KEY)).toContain("Private draft");
    composer.unmount();

    mountComposer(undefined, "different-account-or-work-item");
    expect(editor().value).toBe("<p></p>");
  });

  it("keeps the draft after a failed post and clears it after a successful retry", async () => {
    const createComment = vi
      .fn<TCommentsOperations["createComment"]>()
      .mockResolvedValueOnce(undefined)
      .mockResolvedValueOnce({ id: "posted" });
    const composer = mountComposer(createComment);
    const html = "<p>Retry this comment</p>";
    typeComment(html);

    await postComment();
    expect(createComment).toHaveBeenCalledTimes(1);
    expect(editor().value).toBe(html);
    expect(window.localStorage.getItem(DRAFT_KEY)).toContain(html);

    await postComment();
    expect(createComment).toHaveBeenCalledTimes(2);
    expect(editor().value).toBe("<p></p>");
    composer.unmount();
    expect(window.localStorage.getItem(DRAFT_KEY)).toBeNull();
  });

  it("discards a saved draft when the editor is emptied", () => {
    const composer = mountComposer();
    typeComment("<p>Draft to discard</p>");
    window.dispatchEvent(new Event("pagehide"));
    typeComment("<p></p>");
    composer.unmount();

    expect(window.localStorage.getItem(DRAFT_KEY)).toBeNull();
    mountComposer();
    expect(editor().value).toBe("<p></p>");
  });

  it("keeps edits made while a post is in flight", async () => {
    let finishPost: ((result: { id: string }) => void) | undefined;
    const post = new Promise<{ id: string }>((resolve) => {
      finishPost = resolve;
    });
    const composer = mountComposer(() => post);
    typeComment("<p>First comment</p>");
    await postComment();

    const nextDraft = "<p>Next comment</p>";
    typeComment(nextDraft);
    await act(async () => {
      finishPost?.({ id: "posted" });
    });
    expect(editor().value).toBe(nextDraft);
    composer.unmount();

    mountComposer();
    expect(editor().value).toBe(nextDraft);
  });

  it("does not overwrite a newer draft when an earlier post finishes after navigation", async () => {
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ html: "<p>First comment</p>", assetIds: ["upload"] }));
    let finishPost: ((result: { id: string }) => void) | undefined;
    const post = new Promise<{ id: string }>((resolve) => {
      finishPost = resolve;
    });
    const firstComposer = mountComposer(() => post);
    await postComment();
    typeComment("<p>Earlier draft</p>");
    firstComposer.unmount();

    const nextDraft = "<p>Newer draft</p>";
    const secondComposer = mountComposer();
    typeComment(nextDraft);
    secondComposer.unmount();

    vi.useFakeTimers();
    await act(async () => {
      finishPost?.({ id: "posted" });
    });
    vi.advanceTimersByTime(1000);
    mountComposer();
    expect(editor().value).toBe(nextDraft);
  });

  it("blocks a duplicate post after remount and clears the submitted draft on success", async () => {
    let finish: ((result: { id: string }) => void) | undefined;
    const pending = new Promise<{ id: string }>((resolve) => {
      finish = resolve;
    });
    const createComment = vi.fn<TCommentsOperations["createComment"]>().mockReturnValue(pending);
    const first = mountComposer(createComment);
    typeComment("<p>Posting</p>");
    await postComment();
    first.unmount();

    mountComposer(createComment);
    expect(editor().value).toBe("<p>Posting</p>");
    await postComment();
    expect(createComment).toHaveBeenCalledTimes(1);

    await act(async () => {
      finish?.({ id: "posted" });
    });
    expect(editor().value).toBe("<p></p>");
    expect(window.localStorage.getItem(DRAFT_KEY)).toBeNull();
  });

  it("keeps edits in a replacement composer without retaining the posted upload IDs", async () => {
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ html: "<p>First</p>", assetIds: ["posted-upload"] }));
    let finish: ((result: { id: string }) => void) | undefined;
    const pending = new Promise<{ id: string }>((resolve) => {
      finish = resolve;
    });
    const first = mountComposer(() => pending);
    await postComment();
    first.unmount();

    const replacement = mountComposer();
    typeComment("<p>Later edit</p>");
    await act(async () => {
      finish?.({ id: "posted" });
    });

    expect(editor().value).toBe("<p>Later edit</p>");
    replacement.unmount();
    expect(window.localStorage.getItem(DRAFT_KEY)).toBe(JSON.stringify({ html: "<p>Later edit</p>", assetIds: [] }));
  });

  it("retries a failed storage write when leaving", () => {
    vi.useFakeTimers();
    const setItem = vi.spyOn(Storage.prototype, "setItem").mockImplementationOnce(() => {
      throw new DOMException("Storage unavailable");
    });
    const view = mountComposer();
    typeComment("<p>Persist after storage recovers</p>");
    vi.advanceTimersByTime(400);
    expect(setItem).toHaveBeenCalledTimes(1);
    view.unmount();

    mountComposer();
    expect(editor().value).toBe("<p>Persist after storage recovers</p>");
    expect(window.localStorage.getItem(DRAFT_KEY)).toContain("Persist after storage recovers");
  });

  it("allows posting when local storage is unavailable", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("Storage blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("Storage blocked");
    });
    const createComment = vi.fn<TCommentsOperations["createComment"]>().mockResolvedValue({ id: "posted" });
    mountComposer(createComment);
    typeComment("<p>Still postable</p>");

    await postComment();
    expect(createComment).toHaveBeenCalledTimes(1);
    expect(editor().value).toBe("<p></p>");
  });

  it("associates a restored upload even if its removal was undone", async () => {
    const assetIds = ["image-id"];
    const html = '<p><image-component src="image-id"></image-component></p>';
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ html, assetIds }));
    const createComment = vi.fn<TCommentsOperations["createComment"]>().mockResolvedValue({ id: "posted-comment" });
    mountComposer(createComment);
    typeComment("<p></p>");
    expect(window.localStorage.getItem(DRAFT_KEY)).toBeNull();
    typeComment(html);

    await postComment();
    expect(createComment).toHaveBeenCalledWith(expect.objectContaining({ comment_html: html }));
    expect(bindProjectAssets).toHaveBeenCalledWith("workspace", "project", "posted-comment", { asset_ids: assetIds });
  });
});
