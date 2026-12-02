/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { createServer, get } from "node:http";
import type { Server } from "node:http";
import type { AddressInfo } from "node:net";
import { afterAll, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { fetchPublicImage, isPublicAddress } from "@/lib/public-image-fetch";

describe("isPublicAddress", () => {
  it.each([
    "0.0.0.0",
    "10.1.2.3",
    "100.64.0.1",
    "127.0.0.1",
    "169.254.169.254",
    "172.16.0.1",
    "172.31.255.255",
    "192.0.0.8",
    "192.168.1.1",
    "198.18.0.1",
    "224.0.0.1",
    "255.255.255.255",
    "::",
    "::1",
    "::ffff:127.0.0.1",
    "::ffff:8.8.8.8",
    "64:ff9b::7f00:1",
    "2001::1",
    "2001:db8::1",
    "2002:7f00:1::",
    "fc00::1",
    "fd12::1",
    "fe80::1",
    "ff02::1",
    "not-an-ip",
  ])("refuses %s", (address) => {
    expect(isPublicAddress(address)).toBe(false);
  });

  it.each(["1.1.1.1", "8.8.8.8", "100.63.255.255", "100.128.0.1", "172.32.0.1", "2606:4700:4700::1111"])(
    "allows %s",
    (address) => {
      expect(isPublicAddress(address)).toBe(true);
    }
  );
});

describe("fetchPublicImage", () => {
  let server: Server;
  let port: number;
  let requests = 0;

  beforeAll(async () => {
    server = createServer((_req, res) => {
      requests += 1;
      res.end("not an image");
    });
    await new Promise<void>((resolve) => server.listen(0, resolve));
    port = (server.address() as AddressInfo).port;
  });

  afterAll(() => new Promise((resolve) => server.close(resolve)));

  beforeEach(() => {
    requests = 0;
  });

  it.each([
    (p: number) => `http://127.0.0.1:${p}/a.png`,
    // other spellings of the loopback address, normalized by the URL parser
    (p: number) => `http://2130706433:${p}/a.png`,
    (p: number) => `http://0x7f000001:${p}/a.png`,
    (p: number) => `http://127.1:${p}/a.png`,
    (p: number) => `http://[::1]:${p}/a.png`,
    (p: number) => `http://[::ffff:127.0.0.1]:${p}/a.png`,
    // a name that resolves to a non-public address
    (p: number) => `http://localhost:${p}/a.png`,
  ])("refuses a source that reaches a non-public address (%#)", async (build) => {
    await expect(fetchPublicImage(build(port))).rejects.toThrow();
    expect(requests).toBe(0);
  });

  it("does not reuse a pooled connection to a non-public host", async () => {
    // another client (the API calls) may leave a keep-alive socket to the same host open
    await new Promise<void>((resolve, reject) =>
      get(`http://localhost:${port}/warm`, (res) => res.resume().on("end", resolve)).on("error", reject)
    );
    await expect(fetchPublicImage(`http://localhost:${port}/a.png`)).rejects.toThrow();
    expect(requests).toBe(1);
  });

  it.each(["file:///etc/passwd", "/etc/passwd", "ftp://example.com/a.png", "data:image/png;base64,AA=="])(
    "refuses the source %s",
    async (src) => {
      await expect(fetchPublicImage(src)).rejects.toThrow();
    }
  );
});
