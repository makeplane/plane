/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { afterEach, describe, expect, it, vi } from "vitest";
import { InstanceService } from "@plane/services";
import type { IInstanceConfiguration } from "@plane/types";
import { RootStore } from "./root.store";

function language(value: string): IInstanceConfiguration {
  return {
    id: "language",
    key: "DEFAULT_LANGUAGE",
    value,
    created_at: "",
    updated_at: "",
    created_by: null,
    updated_by: null,
  };
}

function pendingResponse() {
  let resolve!: (rows: IInstanceConfiguration[]) => void;
  const promise = new Promise<IInstanceConfiguration[]>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

async function setup() {
  const read = vi.spyOn(InstanceService.prototype, "configurations").mockResolvedValueOnce([language("en")]);
  const save = vi.spyOn(InstanceService.prototype, "updateConfigurations").mockResolvedValue([language("es")]);
  const { instance } = new RootStore();
  await instance.fetchInstanceConfigurations();
  return { instance, read, save };
}

describe("instance configuration refresh", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it.each(["before", "during"])("ignores a late refresh started %s a successful save", async (timing) => {
    const { instance, read } = await setup();
    const refresh = pendingResponse();
    read.mockReturnValueOnce(refresh.promise);

    const earlierRead = timing === "before" ? instance.fetchInstanceConfigurations() : undefined;
    const saving = instance.updateInstanceConfigurations({ DEFAULT_LANGUAGE: "es" });
    const reading = earlierRead ?? instance.fetchInstanceConfigurations();

    await saving;
    refresh.resolve([language("en")]);
    expect(await reading).toEqual([language("es")]);
    expect(instance.formattedConfig?.DEFAULT_LANGUAGE).toBe("es");

    read.mockResolvedValueOnce([language("fr")]);
    await instance.fetchInstanceConfigurations();
    expect(instance.formattedConfig?.DEFAULT_LANGUAGE).toBe("fr");
  });

  it("ignores a refresh overtaken by a save even while the save is pending", async () => {
    const { instance, read, save } = await setup();
    const patch = pendingResponse();
    save.mockReturnValueOnce(patch.promise);
    read.mockResolvedValueOnce([language("fr")]);
    const reading = instance.fetchInstanceConfigurations();
    const saving = instance.updateInstanceConfigurations({ DEFAULT_LANGUAGE: "es" });

    await reading;
    expect(instance.formattedConfig?.DEFAULT_LANGUAGE).toBe("en");
    patch.resolve([language("es")]);
    await saving;
    expect(instance.formattedConfig?.DEFAULT_LANGUAGE).toBe("es");
  });

  it("keeps the newest refresh when two reads finish out of order", async () => {
    const { instance, read } = await setup();
    const older = pendingResponse();
    read.mockReturnValueOnce(older.promise).mockResolvedValueOnce([language("fr")]);
    const reading = instance.fetchInstanceConfigurations();
    await instance.fetchInstanceConfigurations();

    older.resolve([language("en")]);
    await reading;
    expect(instance.formattedConfig?.DEFAULT_LANGUAGE).toBe("fr");
  });

  it("ignores errors from superseded reads but still reports a current failure", async () => {
    const { instance, read } = await setup();
    const error = new Error("refresh failed");
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    read
      .mockRejectedValueOnce(error)
      .mockResolvedValueOnce([language("fr")])
      .mockRejectedValueOnce(error);
    const stale = instance.fetchInstanceConfigurations();
    const current = instance.fetchInstanceConfigurations();
    await expect(stale).resolves.toEqual([language("en")]);
    await current;
    await expect(instance.fetchInstanceConfigurations()).rejects.toBe(error);
    expect(instance.formattedConfig?.DEFAULT_LANGUAGE).toBe("fr");
  });

  it("allows another refresh after a rejected save", async () => {
    const { instance, read, save } = await setup();
    const error = new Error("save failed");
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    save.mockRejectedValueOnce(error);
    await expect(instance.updateInstanceConfigurations({ DEFAULT_LANGUAGE: "es" })).rejects.toBe(error);
    expect(instance.formattedConfig?.DEFAULT_LANGUAGE).toBe("en");

    read.mockResolvedValueOnce([language("fr")]);
    await instance.fetchInstanceConfigurations();
    expect(instance.formattedConfig?.DEFAULT_LANGUAGE).toBe("fr");
  });
});
