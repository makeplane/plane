/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { deepStrictEqual, strictEqual } from "node:assert";
import { test } from "node:test";
import { autorun, observable, runInAction } from "mobx";
import type { CoreRootStore } from "@/store/root.store";
import type { TProjectPage } from "@/store/pages/project-page";
import { ProjectPageStore } from "@/store/pages/project-page.store";

test("page search reuses tab membership and tracks moves, archive and replacement", (t) => {
  const router = observable({ projectId: "one" });
  const store = new ProjectPageStore({ router } as CoreRootStore);
  const projects = observable.array(["one"]);
  const archived = observable.box<string | undefined>();
  let reads = 0;
  class Page {
    id = "a";
    access = 0;
    constructor(public name: string) {}
    get archived_at() {
      return archived.get();
    }
    get project_ids() {
      reads++;
      return projects.slice();
    }
  }
  const setPage = (name: string) => {
    store.data.a = new Page(name) as TProjectPage;
  };
  runInAction(() => setPage("Plan"));
  let all: string[] | undefined;
  let matches: string[] | undefined;
  t.after(
    autorun(() => {
      all = store.getCurrentProjectPageIdsByTab("public");
      matches = store.getCurrentProjectFilteredPageIdsByTab("public");
    })
  );
  const initial = reads;
  strictEqual(initial, 1, "both selectors should share the membership check");
  store.updateFilters("searchQuery", "Draft");
  deepStrictEqual(all, ["a"]);
  deepStrictEqual(matches, []);
  store.updateFilters("searchQuery", "pLaN");
  deepStrictEqual(matches, ["a"]);
  strictEqual(reads, initial, "search should not recheck project membership");
  runInAction(() => projects.replace(["two"]));
  deepStrictEqual(matches, []);
  runInAction(() => {
    router.projectId = "two";
  });
  deepStrictEqual(matches, ["a"]);
  runInAction(() => archived.set("2025-01-01"));
  deepStrictEqual(all, []);
  runInAction(() => archived.set(undefined));
  deepStrictEqual(all, ["a"]);
  store.updateFilters("searchQuery", "draft");
  runInAction(() => setPage("Draft"));
  deepStrictEqual(matches, ["a"]);
});
