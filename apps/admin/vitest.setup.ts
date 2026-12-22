/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * Newer Node versions expose an experimental global `localStorage` that throws unless
 * `--localstorage-file` is set, and it shadows jsdom's own. Replace it with a plain in-memory
 * Storage so the language store works under test (same approach as apps/web).
 */
class MemoryStorage {
  private items = new Map<string, string>();

  get length(): number {
    return this.items.size;
  }
  clear(): void {
    this.items.clear();
  }
  getItem(key: string): string | null {
    return this.items.get(key) ?? null;
  }
  key(index: number): string | null {
    return Array.from(this.items.keys())[index] ?? null;
  }
  removeItem(key: string): void {
    this.items.delete(key);
  }
  setItem(key: string, value: string): void {
    this.items.set(key, String(value));
  }
}

const storage = new MemoryStorage();
Object.defineProperty(globalThis, "localStorage", { value: storage, configurable: true });
if (typeof window !== "undefined" && window !== (globalThis as unknown)) {
  Object.defineProperty(window, "localStorage", { value: storage, configurable: true });
}
