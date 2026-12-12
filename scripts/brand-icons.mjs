/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// Draws the placeholder icons (a white "P" on indigo) over the icon files of the apps.
// Replace them with designed ones when there is a logo: node scripts/brand-icons.mjs
import { writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { deflateSync } from "node:zlib";

const root = fileURLToPath(new URL("..", import.meta.url));
const BACKGROUND = [79, 70, 229];
const GLYPH = [255, 255, 255];
const SAMPLES = 4;

const inBox = (x, y, left, top, right, bottom) => x >= left && x <= right && y >= top && y <= bottom;
const inBowl = (x, y, radius) => x >= 0.55 && Math.hypot(x - 0.55, y - 0.41) <= radius;

const inLetter = (x, y) => {
  const outer = inBox(x, y, 0.3, 0.22, 0.55, 0.6) || inBowl(x, y, 0.19) || inBox(x, y, 0.3, 0.22, 0.44, 0.78);
  const hole = inBox(x, y, 0.44, 0.34, 0.55, 0.48) || inBowl(x, y, 0.07);
  return outer && !hole;
};

const inPlate = (x, y, radius) => {
  const dx = Math.max(radius - x, 0, x - (1 - radius));
  const dy = Math.max(radius - y, 0, y - (1 - radius));
  return Math.hypot(dx, dy) <= radius;
};

const CRC = Array.from({ length: 256 }, (_, n) => {
  let c = n;
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});

const chunk = (type, data) => {
  const body = Buffer.concat([Buffer.from(type, "ascii"), data]);
  let crc = 0xffffffff;
  for (const byte of body) crc = CRC[(crc ^ byte) & 0xff] ^ (crc >>> 8);
  const out = Buffer.alloc(body.length + 8);
  out.writeUInt32BE(data.length, 0);
  body.copy(out, 4);
  out.writeUInt32BE((crc ^ 0xffffffff) >>> 0, body.length + 4);
  return out;
};

function png(size, radius) {
  const rows = Buffer.alloc(size * (size * 4 + 1));
  for (let py = 0; py < size; py++) {
    for (let px = 0; px < size; px++) {
      let plate = 0;
      let letter = 0;
      for (let sy = 0; sy < SAMPLES; sy++) {
        for (let sx = 0; sx < SAMPLES; sx++) {
          const x = (px + (sx + 0.5) / SAMPLES) / size;
          const y = (py + (sy + 0.5) / SAMPLES) / size;
          if (!inPlate(x, y, radius)) continue;
          plate++;
          if (inLetter(x, y)) letter++;
        }
      }
      const at = py * (size * 4 + 1) + 1 + px * 4;
      const share = plate ? letter / plate : 0;
      for (let c = 0; c < 3; c++) rows[at + c] = Math.round(BACKGROUND[c] + (GLYPH[c] - BACKGROUND[c]) * share);
      rows[at + 3] = Math.round((plate / (SAMPLES * SAMPLES)) * 255);
    }
  }
  const header = Buffer.alloc(13);
  header.writeUInt32BE(size, 0);
  header.writeUInt32BE(size, 4);
  header.set([8, 6, 0, 0, 0], 8);
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk("IHDR", header),
    chunk("IDAT", deflateSync(rows)),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

/** An .ico that holds PNG images, which every current browser reads. */
function ico(sizes) {
  const images = sizes.map((size) => png(size, 0.22));
  const head = Buffer.alloc(6 + 16 * sizes.length);
  head.writeUInt16LE(1, 2);
  head.writeUInt16LE(sizes.length, 4);
  let offset = head.length;
  images.forEach((image, i) => {
    const entry = 6 + 16 * i;
    head.writeUInt8(sizes[i], entry);
    head.writeUInt8(sizes[i], entry + 1);
    head.writeUInt16LE(1, entry + 4);
    head.writeUInt16LE(32, entry + 6);
    head.writeUInt32LE(image.length, entry + 8);
    head.writeUInt32LE(offset, entry + 12);
    offset += image.length;
  });
  return Buffer.concat([head, ...images]);
}

const save = (path, content) => writeFileSync(root + path, content);

for (const app of ["web", "admin", "space"]) {
  save(`apps/${app}/app/assets/favicon/favicon-16x16.png`, png(16, 0.22));
  save(`apps/${app}/app/assets/favicon/favicon-32x32.png`, png(32, 0.22));
  save(`apps/${app}/app/assets/favicon/favicon.ico`, ico([16, 32, 48]));
  // the home screens of phones cut their own corners, so these are full squares
  save(`apps/${app}/app/assets/favicon/apple-touch-icon.png`, png(180, 0));
  save(`apps/${app}/public/favicon/android-chrome-192x192.png`, png(192, 0));
  save(`apps/${app}/public/favicon/android-chrome-512x512.png`, png(512, 0));
}
save("apps/web/app/assets/icons/icon-180x180.png", png(180, 0));
save("apps/web/app/assets/icons/icon-512x512.png", png(512, 0.22));
for (const size of [192, 348, 512]) save(`apps/web/public/icons/icon-${size}x${size}.png`, png(size, 0.22));
save("apps/api/plane/static/logos/Logo.png", png(192, 0.22));
