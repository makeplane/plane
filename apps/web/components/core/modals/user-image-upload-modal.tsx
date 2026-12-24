/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import { useState } from "react";
import { observer } from "mobx-react";
import { useDropzone } from "react-dropzone";
// plane imports
import { ACCEPTED_AVATAR_IMAGE_MIME_TYPES_FOR_REACT_DROPZONE, MAX_FILE_SIZE } from "@plane/constants";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogInfo,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { UserOutline } from "@makeplane/propel/icons";
import { setToast } from "@plane/blocks/toast";
import { EFileAssetType } from "@plane/types";
import { getAssetIdFromUrl, getFileURL, checkURLValidity } from "@plane/utils";
// services
import { FileService } from "@/services/file.service";
const fileService = new FileService();

type Props = {
  handleRemove: () => Promise<void>;
  isOpen: boolean;
  onClose: () => void;
  onSuccess: (url: string) => void;
  value: string | null;
};

export const UserImageUploadModal = observer(function UserImageUploadModal(props: Props) {
  const { t } = useTranslation();
  const { handleRemove, isOpen, onClose, onSuccess, value } = props;
  // states
  const [image, setImage] = useState<File | null>(null);
  const [isRemoving, setIsRemoving] = useState(false);
  const [isImageUploading, setIsImageUploading] = useState(false);

  const onDrop = (acceptedFiles: File[]) => setImage(acceptedFiles[0]);

  const { getRootProps, getInputProps, isDragActive, fileRejections } = useDropzone({
    onDrop,
    accept: ACCEPTED_AVATAR_IMAGE_MIME_TYPES_FOR_REACT_DROPZONE,
    maxSize: MAX_FILE_SIZE,
    multiple: false,
  });

  const handleClose = () => {
    setImage(null);
    setIsImageUploading(false);
    onClose();
  };

  const handleSubmit = async () => {
    if (!image) return;
    setIsImageUploading(true);

    try {
      const { asset_url } = await fileService.uploadUserAsset(
        {
          entity_identifier: "",
          entity_type: EFileAssetType.USER_AVATAR,
        },
        image
      );
      onSuccess(asset_url);
      setImage(null);
    } catch (error) {
      setToast({
        type: "error",
        title: t("onboarding.common.error"),
        message: error?.toString() ?? t("onboarding.upload.failed"),
      });
      throw new Error("Error in uploading file.", { cause: error });
    } finally {
      setIsImageUploading(false);
    }
  };

  const handleImageRemove = async () => {
    if (!value) return;
    setIsRemoving(true);
    try {
      if (checkURLValidity(value)) {
        await fileService.deleteOldUserAsset(value);
      } else {
        const assetId = getAssetIdFromUrl(value);
        await fileService.deleteUserAsset(assetId);
      }
      await handleRemove();
    } catch (error) {
      console.log("Error in uploading user asset:", error);
    } finally {
      setIsRemoving(false);
    }
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) handleClose();
      }}
    >
      <DialogContent size="sm">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>{t("onboarding.profile.upload_image")}</DialogTitle>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            <div className="space-y-5">
              <div className="space-y-3">
                <div className="flex items-center justify-center gap-3">
                  <div
                    {...getRootProps()}
                    className={`relative grid h-80 w-80 cursor-pointer place-items-center rounded-lg p-12 text-center focus:ring-2 focus:ring-accent-strong focus:ring-offset-2 focus:outline-none ${
                      (image === null && isDragActive) || !value
                        ? "border-2 border-dashed border-subtle hover:bg-surface-2"
                        : ""
                    }`}
                  >
                    {image !== null || (value && value !== "") ? (
                      <>
                        <button
                          type="button"
                          className="absolute top-0 right-0 z-40 translate-x-1/2 -translate-y-1/2 rounded-sm bg-surface-2 px-2 py-0.5 text-caption-sm-medium text-secondary"
                        >
                          {t("edit")}
                        </button>
                        <img
                          src={image ? URL.createObjectURL(image) : value ? getFileURL(value) : ""}
                          alt="image"
                          className="absolute top-0 left-0 h-full w-full rounded-md object-cover"
                        />
                      </>
                    ) : (
                      <div>
                        <UserOutline className="mx-auto h-16 w-16 text-secondary" />
                        <span className="mt-2 block text-body-xs-medium text-secondary">
                          {isDragActive ? t("onboarding.upload.drop") : t("onboarding.upload.drag")}
                        </span>
                      </div>
                    )}

                    <input {...getInputProps()} />
                  </div>
                </div>
                {fileRejections.length > 0 && (
                  <p className="text-body-xs-regular text-danger-primary">
                    {fileRejections[0].errors[0].code === "file-too-large"
                      ? t("onboarding.upload.too_large")
                      : t("onboarding.upload.bad_format")}
                  </p>
                )}
              </div>
              <p className="text-body-xs-regular text-secondary">
                <span dir="ltr">.jpeg, .jpg, .png, .webp</span>
              </p>
            </div>
          </DialogBody>
        </DialogMain>
        <DialogActions>
          <DialogInfo>
            <Button
              variant="danger"
              size="md"
              stretch="auto"
              label={isRemoving ? t("onboarding.upload.removing") : t("onboarding.upload.remove")}
              onClick={handleImageRemove}
              disabled={!value}
            />
          </DialogInfo>
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            label={t("onboarding.upload.cancel")}
            onClick={handleClose}
          />
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            label={isImageUploading ? t("onboarding.upload.uploading") : t("onboarding.upload.save")}
            onClick={handleSubmit}
            disabled={!image}
            loading={isImageUploading}
          />
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
});
