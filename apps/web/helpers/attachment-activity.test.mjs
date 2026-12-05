/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import assert from "node:assert/strict";
import { test } from "node:test";
import { getAttachmentUploadMessage } from "./attachment-activity.ts";

const keyPrefix = "b807ccfa-f160-4ee3-af9c-f15cd7fc574d/c76f3ef65be54f83b15a8db228887ac2-";

test("upload activity preserves the filename exactly, including spaces, punctuation and non-ASCII characters", () => {
  for (const name of ["Q4 – résumé (final)-2.pdf", "100% #1.csv", "README"]) {
    assert.equal(getAttachmentUploadMessage(keyPrefix + name), `uploaded “${name}”`);
  }
});

test("upload activity falls back to a generic message for missing and unrecognized asset keys", () => {
  for (const asset of [null, undefined, "", keyPrefix, "https://storage.example.com/" + keyPrefix + "a.txt?sig=abc"]) {
    assert.equal(getAttachmentUploadMessage(asset), "uploaded a new attachment");
  }
});
