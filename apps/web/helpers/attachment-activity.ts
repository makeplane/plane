/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export function getAttachmentUploadMessage(asset: string | null | undefined): string {
  // Upload activities store the object key as <workspace UUID>/<random hex UUID>-<filename>.
  const fileName = asset?.match(/^[\da-f-]{36}\/[\da-f]{32}-([^/]+)$/i)?.[1];
  return fileName ? `uploaded “${fileName}”` : "uploaded a new attachment";
}
