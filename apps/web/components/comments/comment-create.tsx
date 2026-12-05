/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { observer } from "mobx-react";
import { useForm, Controller } from "react-hook-form";
// plane imports
import { CommentBox } from "@plane/blocks/comment-box";
import { EIssueCommentAccessSpecifier } from "@plane/constants";
import type { EditorRefApi } from "@plane/editor";
import { useTranslation } from "@plane/i18n";
import type { TIssueComment, TCommentsOperations } from "@plane/types";
import { isCommentEmpty } from "@plane/utils";
// components
import { LiteTextEditor } from "@/components/editor/lite-text";
import { IssueCommentToolbar } from "@/components/editor/lite-text/toolbar";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
// services
import { FileService } from "@/services/file.service";
import { createCommentDraft } from "./comment-draft";

type TCommentCreate = {
  entityId: string;
  workspaceSlug: string;
  activityOperations: TCommentsOperations;
  projectId?: string;
  draftKey?: string;
  onSubmitCallback?: (elementId: string) => void;
};

// services
const fileService = new FileService();
const EMPTY_COMMENT = "<p></p>";

export const CommentCreate = observer(function CommentCreate(props: TCommentCreate) {
  const { workspaceSlug, entityId, activityOperations, projectId, onSubmitCallback, draftKey } = props;
  // translation
  const { t } = useTranslation();
  // states
  const [draft] = useState(() => (draftKey ? createCommentDraft(draftKey) : undefined));
  const [isEditorReady, setIsEditorReady] = useState(false);
  const [isPostingDraft, setIsPostingDraft] = useState(() => draft?.isPosting() ?? false);
  // refs
  const editorRef = useRef<EditorRefApi>(null);
  const uploadedAssetIds = useRef(draft?.initial?.assetIds ?? []);
  const posting = useRef(false);
  // store hooks
  const workspaceStore = useWorkspace();
  // derived values
  const workspaceId = workspaceStore.getWorkspaceBySlug(workspaceSlug)?.id as string;
  // form info
  const {
    handleSubmit,
    getValues,
    control,
    watch,
    formState: { isSubmitting: isSubmittingForm },
    reset,
  } = useForm<Partial<TIssueComment>>({
    defaultValues: {
      comment_html: draft?.initial?.html ?? EMPTY_COMMENT,
    },
  });

  useEffect(() => {
    if (!draft) return;
    const flushWhenHidden = () => {
      if (document.visibilityState === "hidden") draft.flush();
    };
    window.addEventListener("pagehide", draft.flush);
    document.addEventListener("visibilitychange", flushWhenHidden);
    return () => {
      window.removeEventListener("pagehide", draft.flush);
      document.removeEventListener("visibilitychange", flushWhenHidden);
      draft.flush();
    };
  }, [draft]);

  const saveDraft = (html: string) => {
    if (isCommentEmpty(html)) {
      draft?.clear();
    } else {
      draft?.save({ html, assetIds: uploadedAssetIds.current });
    }
  };

  const reconcilePostedComment = useCallback(
    (html: string, assetIds: string[]) => {
      const currentHTML = getValues("comment_html");
      if (currentHTML === html) {
        draft?.clear();
        uploadedAssetIds.current = [];
        reset({ comment_html: EMPTY_COMMENT });
        editorRef.current?.clearEditor();
      } else if (assetIds.length > 0) {
        uploadedAssetIds.current = uploadedAssetIds.current.filter((id) => !assetIds.includes(id));
        if (currentHTML && !isCommentEmpty(currentHTML)) {
          draft?.updateIfCurrent({ html: currentHTML, assetIds: uploadedAssetIds.current });
        }
      }
    },
    [draft, getValues, reset]
  );

  useLayoutEffect(
    () =>
      draft?.subscribe((pending, submitted) => {
        setIsPostingDraft(pending);
        if (submitted) reconcilePostedComment(submitted.html, submitted.assetIds);
      }),
    [draft, reconcilePostedComment]
  );

  const onSubmit = async (formData: Partial<TIssueComment>) => {
    const html = formData.comment_html;
    if (!html || posting.current || isCommentEmpty(html) || !editorRef.current?.isEditorReadyToDiscard()) return;
    const finish = draft?.beginSubmission();
    if (draft && !finish) return;

    posting.current = true;
    draft?.flush();
    const assetIds = uploadedAssetIds.current;
    let submitted = false;
    try {
      const comment = await activityOperations.createComment(formData);
      if (!comment?.id) return;
      submitted = true;

      onSubmitCallback?.(comment.id);
      if (assetIds.length > 0) {
        if (projectId) {
          await fileService.updateBulkProjectAssetsUploadStatus(workspaceSlug, projectId, comment.id, {
            asset_ids: assetIds,
          });
        } else {
          await fileService.updateBulkWorkspaceAssetsUploadStatus(workspaceSlug, comment.id, {
            asset_ids: assetIds,
          });
        }
      }
    } catch (error) {
      console.error(error);
    } finally {
      posting.current = false;
      if (submitted) {
        // The submitting composer may already be unmounted. Its storage snapshot still
        // guards deletion, and the listeners reconcile any currently mounted replacements.
        if (draft && getValues("comment_html") === html) draft.clear();
        if (!draft) reconcilePostedComment(html, assetIds);
      }
      finish?.(submitted ? { html, assetIds } : undefined);
    }
  };

  const isSubmitting = isSubmittingForm || isPostingDraft;
  const commentHTML = watch("comment_html");
  const isEmpty = isCommentEmpty(commentHTML ?? undefined);
  const canSubmit = !isEmpty && isEditorReady && !!editorRef.current?.isEditorReadyToDiscard();

  return (
    <div className="sticky bottom-0 z-[4] bg-surface-1 sm:static">
      <Controller
        name="access"
        control={control}
        render={({ field: { onChange: onAccessChange, value: accessValue } }) => (
          <Controller
            name="comment_html"
            control={control}
            render={({ field: { value, onChange } }) => (
              <CommentBox
                submitLabel={t("common.comment")}
                onSubmit={() => void handleSubmit(onSubmit)()}
                canSubmit={canSubmit}
                isSubmitting={isSubmitting}
                toolbar={
                  <IssueCommentToolbar
                    accessSpecifier={accessValue ?? EIssueCommentAccessSpecifier.INTERNAL}
                    handleAccessChange={onAccessChange}
                    executeCommand={(item) => {
                      // TODO: update this while toolbar homogenization
                      // @ts-expect-error type mismatch here
                      editorRef.current?.executeMenuItemCommand({
                        itemKey: item.itemKey,
                        ...item.extraProps,
                      });
                    }}
                    handleSubmit={(e) => void handleSubmit(onSubmit)(e)}
                    isCommentEmpty={isEmpty}
                    isSubmitting={isSubmitting}
                    showAccessSpecifier={false}
                    showSubmitButton={false}
                    editorRef={isEditorReady ? editorRef.current : null}
                  />
                }
                editor={
                  <LiteTextEditor
                    editable
                    workspaceId={workspaceId}
                    id={"add_comment_" + entityId}
                    value={null}
                    workspaceSlug={workspaceSlug}
                    projectId={projectId}
                    onEnterKeyPress={() => void handleSubmit(onSubmit)()}
                    ref={editorRef}
                    handleEditorReady={setIsEditorReady}
                    initialValue={value ?? EMPTY_COMMENT}
                    containerClassName="min-h-min max-h-[200px] overflow-y-auto overscroll-contain"
                    onChange={(_json, html) => {
                      onChange(html);
                      saveDraft(html);
                    }}
                    isSubmitting={isSubmitting}
                    uploadFile={async (blockId, file) => {
                      const { asset_id } = await activityOperations.uploadCommentAsset(blockId, file);
                      uploadedAssetIds.current = [...uploadedAssetIds.current, asset_id];
                      return asset_id;
                    }}
                    duplicateFile={async (assetId: string) => {
                      const { asset_id } = await activityOperations.duplicateCommentAsset(assetId);
                      uploadedAssetIds.current = [...uploadedAssetIds.current, asset_id];
                      return asset_id;
                    }}
                    variant="none"
                    parentClassName="w-full rounded-none border-0 p-0"
                    displayConfig={{
                      fontSize: "small-font",
                    }}
                  />
                }
              />
            )}
          />
        )}
      />
    </div>
  );
});
