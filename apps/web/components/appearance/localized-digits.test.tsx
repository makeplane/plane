/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { act, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { LocalizedDigits } from "./localized-digits";

const settle = () =>
  act(async () => {
    await Promise.resolve();
  });

const setLanguage = (lang: string) => document.documentElement.setAttribute("lang", lang);

describe("LocalizedDigits", () => {
  afterEach(() => {
    document.body.innerHTML = "";
    document.documentElement.removeAttribute("lang");
  });

  it("writes the digits already on the page in the Persian script", async () => {
    setLanguage("fa");
    document.body.innerHTML = '<p id="a">TEST-19: 3 از 45</p>';

    render(<LocalizedDigits />);
    await settle();

    expect(document.getElementById("a")?.textContent).toBe("TEST-۱۹: ۳ از ۴۵");
  });

  it("uses the Arabic script for Arabic", async () => {
    setLanguage("ar");
    document.body.innerHTML = '<p id="a">12 : 456</p>';

    render(<LocalizedDigits />);
    await settle();

    expect(document.getElementById("a")?.textContent).toBe("١٢ : ٤٥٦");
  });

  it("changes the numbers that arrive later, and the ones that change", async () => {
    setLanguage("fa");
    render(<LocalizedDigits />);
    await settle();

    const added = document.createElement("span");
    added.textContent = "7 آیتم";
    document.body.append(added);
    await settle();
    expect(added.textContent).toBe("۷ آیتم");

    added.firstChild!.nodeValue = "8 آیتم";
    await settle();
    expect(added.textContent).toBe("۸ آیتم");
  });

  it("does not touch what a person types or code", async () => {
    setLanguage("fa");
    document.body.innerHTML =
      '<textarea id="t">12</textarea><code id="c">x = 12</code><pre id="p">12</pre>' +
      '<div id="e" contenteditable="true">12</div><span id="n" translate="no">12</span><b id="ok">12</b>';

    render(<LocalizedDigits />);
    await settle();

    for (const id of ["t", "c", "p", "e", "n"])
      expect(document.getElementById(id)?.textContent, id).toBe(id === "c" ? "x = 12" : "12");
    expect(document.getElementById("ok")?.textContent).toBe("۱۲");
  });

  it("leaves English pages as they are", async () => {
    setLanguage("en");
    document.body.innerHTML = '<p id="a">TEST-19</p>';

    render(<LocalizedDigits />);
    await settle();

    expect(document.getElementById("a")?.textContent).toBe("TEST-19");
  });

  it("starts when the page changes to Persian", async () => {
    setLanguage("en");
    document.body.innerHTML = '<p id="a">19</p>';
    render(<LocalizedDigits />);
    await settle();

    setLanguage("fa");
    await settle();

    expect(document.getElementById("a")?.textContent).toBe("۱۹");
  });
});
