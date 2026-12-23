/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { RichMessage } from "./rich-message";

afterEach(cleanup);

describe("RichMessage", () => {
  it("places each node where the sentence puts its placeholder", () => {
    const { container } = render(
      <RichMessage
        template="آن را در {field} از {link} بچسبانید."
        parts={{ field: <b>URI</b>, link: <a href="/docs">اینجا</a> }}
      />
    );

    expect(container.innerHTML).toBe('آن را در <b>URI</b> از <a href="/docs">اینجا</a> بچسبانید.');
  });

  it("keeps an unknown placeholder visible so a missing part is noticed", () => {
    const { container } = render(<RichMessage template="Paste into {field}." parts={{}} />);

    expect(container.textContent).toBe("Paste into {field}.");
  });
});
