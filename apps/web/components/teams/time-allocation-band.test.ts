/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getTimeAllocationBand } from "./time-allocation-band";

describe("getTimeAllocationBand", () => {
  it("is brown from 0 up to 20", () => {
    expect(getTimeAllocationBand(0)).toBe("brown");
    expect(getTimeAllocationBand(20)).toBe("brown");
  });

  it("is blue above 20 up to 60", () => {
    expect(getTimeAllocationBand(21)).toBe("blue");
    expect(getTimeAllocationBand(60)).toBe("blue");
  });

  it("is green above 60 up to 80", () => {
    expect(getTimeAllocationBand(61)).toBe("green");
    expect(getTimeAllocationBand(80)).toBe("green");
  });

  it("is yellow above 80 up to 100", () => {
    expect(getTimeAllocationBand(81)).toBe("yellow");
    expect(getTimeAllocationBand(100)).toBe("yellow");
  });

  it("is red above 100", () => {
    expect(getTimeAllocationBand(101)).toBe("red");
    expect(getTimeAllocationBand(250)).toBe("red");
  });
});
