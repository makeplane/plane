/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { lookup } from "node:dns";
import http from "node:http";
import https from "node:https";
import { BlockList, isIP } from "node:net";
import type { LookupFunction } from "node:net";

const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
const DOWNLOAD_TIMEOUT_MS = 8000;

// Ranges that are not the public internet, kept in step with apps/api/plane/utils/ip_address.py.
const NON_PUBLIC = new BlockList();
for (const cidr of [
  "0.0.0.0/8",
  "10.0.0.0/8",
  "100.64.0.0/10",
  "127.0.0.0/8",
  "169.254.0.0/16",
  "172.16.0.0/12",
  "192.0.0.0/24",
  "192.0.2.0/24",
  "192.168.0.0/16",
  "198.18.0.0/15",
  "198.51.100.0/24",
  "203.0.113.0/24",
  "224.0.0.0/3",
  "2001::/23",
  "2001:db8::/32",
  "2002::/16",
]) {
  const [network, prefix] = cidr.split("/");
  NON_PUBLIC.addSubnet(network, Number(prefix), isIP(network) === 6 ? "ipv6" : "ipv4");
}
// IPv6 outside global unicast (loopback, mapped and translated IPv4, unique and link local, multicast) is never public.
const GLOBAL_UNICAST_V6 = new BlockList();
GLOBAL_UNICAST_V6.addSubnet("2000::", 3, "ipv6");

/** Whether an IP address is on the public internet. Anything that is not an IP address is not. */
export const isPublicAddress = (address: string): boolean => {
  try {
    const family = isIP(address);
    if (family === 4) return !NON_PUBLIC.check(address, "ipv4");
    if (family === 6) return GLOBAL_UNICAST_V6.check(address, "ipv6") && !NON_PUBLIC.check(address, "ipv6");
  } catch {
    // an address BlockList cannot parse is not public
  }
  return false;
};

// Resolves like the default lookup, but fails unless every address is public. The socket connects to an address
// checked here, so a second DNS answer cannot swap in an internal one.
const publicLookup: LookupFunction = (hostname, options, callback) => {
  lookup(hostname, { ...options, all: true }, (error, addresses) => {
    if (error) return callback(error, "");
    if (!addresses.length || !addresses.every(({ address }) => isPublicAddress(address))) {
      return callback(new Error(`${hostname} does not resolve to a public address`), "");
    }
    if (options.all) return callback(null, addresses);
    callback(null, addresses[0].address, addresses[0].family);
  });
};

/**
 * Downloads an image from a public http(s) URL. Refuses any other scheme, any host that is or resolves to a
 * non-public address, redirects, non-200 answers, bodies over 10 MB and downloads longer than 8 seconds.
 */
export const fetchPublicImage = (src: string): Promise<Buffer> =>
  new Promise((resolve, reject) => {
    const url = new URL(src);
    // An IP literal is connected to without a lookup, so it is judged here.
    const host = url.hostname.replace(/^\[(.*)\]$/, "$1");
    if ((url.protocol !== "http:" && url.protocol !== "https:") || (isIP(host) && !isPublicAddress(host))) {
      throw new Error("Image source is not a public http(s) URL");
    }

    const request = (url.protocol === "https:" ? https : http).get(
      url,
      // agent: false opens a fresh connection; a pooled keep-alive socket would skip publicLookup.
      { agent: false, lookup: publicLookup },
      (response) => {
        if (response.statusCode !== 200) {
          request.destroy(new Error(`Image source answered ${response.statusCode}`));
          return;
        }
        const chunks: Buffer[] = [];
        let size = 0;
        response.on("data", (chunk: Buffer) => {
          size += chunk.length;
          if (size > MAX_IMAGE_BYTES) {
            request.destroy(new Error("Image is larger than 10 MB"));
            return;
          }
          chunks.push(chunk);
        });
        response.on("end", () => resolve(Buffer.concat(chunks)));
        response.on("error", reject);
      }
    );
    // An absolute deadline: a socket timeout only measures inactivity, so a slow trickle would never trip it.
    const deadline = setTimeout(() => request.destroy(new Error("Image download timed out")), DOWNLOAD_TIMEOUT_MS);
    request.on("close", () => clearTimeout(deadline));
    request.on("error", reject);
  });
