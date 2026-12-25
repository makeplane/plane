/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import common from "./common.json";

describe("Thai translations", () => {
  it("contains core UI translations", () => {
    expect(common.cancel).toBe("ยกเลิก");
    expect(common.save).toBe("บันทึก");
    expect(common.delete).toBe("ลบ");
    expect(common.search).toBe("ค้นหา");
  });
});