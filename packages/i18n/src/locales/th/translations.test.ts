import { describe, expect, it } from "vitest";
import th from "./translations.json";

describe("Thai translations", () => {
  it("contains core UI translations", () => {
    expect(th.common.cancel).toBe("ยกเลิก");
    expect(th.common.save).toBe("บันทึก");
    expect(th.common.delete).toBe("ลบ");
    expect(th.common.search).toBe("ค้นหา");
  });
});