/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it, vi } from "vitest";

// the comment preview pulls in the whole editor, which these checks do not touch
vi.mock("@/components/editor/lite-text", () => ({ LiteTextEditor: () => null }));

import { BASE_NOTIFICATION_CONTENT_MAP } from "./content";

describe("notification content for the workflow engine", () => {
  it("shows the engine's own sentence", () => {
    const content = BASE_NOTIFICATION_CONTENT_MAP.workflow({
      field: "workflow",
      newValue: "این کار بیش از 24 ساعت از موعدش گذشته است",
      oldValue: "",
      verb: "created",
    });

    expect(content).toEqual({
      action: null,
      value: "این کار بیش از 24 ساعت از موعدش گذشته است",
      showConnector: false,
    });
  });
});
