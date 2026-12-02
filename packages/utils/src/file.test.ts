/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { afterEach, expect, it, vi } from "vitest";
import { csvDownload } from "./file";

vi.mock("@plane/constants", () => ({ API_BASE_URL: "" }));

afterEach(() => vi.unstubAllGlobals());

const cases: { name: string; data: Parameters<typeof csvDownload>[0]; expected: string }[] = [
  {
    name: "ordinary token",
    data: { Title: "CI token", "Secret key": "test-secret" },
    expected: "Title,Secret key\nCI token,test-secret",
  },
  { name: "comma", data: { Title: "CI, staging" }, expected: 'Title\n"CI, staging"' },
  {
    name: "quotes and newline",
    data: { Description: 'Owner "Muneer"\nStaging' },
    expected: 'Description\n"Owner ""Muneer""\nStaging"',
  },
  {
    name: "hash before secret",
    data: { Description: "Build #42", "Secret key": "test-secret" },
    expected: "Description,Secret key\nBuild #42,test-secret",
  },
  {
    name: "array and unicode",
    data: [
      ["Title", "URL"],
      ["工程, staging", "https://example.test/#hook"],
    ],
    expected: 'Title,URL\n"工程, staging",https://example.test/#hook',
  },
  { name: "column heading", data: { 'Name, "label"': "value" }, expected: '"Name, ""label"""\nvalue' },
  { name: "carriage return", data: [["one\rtwo", "three\r\nfour"]], expected: '"one\rtwo","three\r\nfour"' },
  { name: "empty values", data: [["", "100%", "a&b?c"]], expected: ",100%,a&b?c" },
];

it.each(cases)("preserves $name in downloaded CSV", async ({ data, expected }) => {
  const link = { href: "", download: "", click: vi.fn() };
  const body = { appendChild: vi.fn(), removeChild: vi.fn() };
  vi.stubGlobal("document", { createElement: vi.fn(() => link), body });

  csvDownload(data, "secret-key");

  expect(await (await fetch(link.href)).text()).toBe(expected);
  expect(link.download).toBe("secret-key.csv");
  expect(link.click).toHaveBeenCalledOnce();
  expect(body.appendChild).toHaveBeenCalledWith(link);
  expect(body.removeChild).toHaveBeenCalledWith(link);
});
