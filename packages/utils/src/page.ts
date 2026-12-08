/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { sortBy } from "lodash-es";
// plane imports
import type {
  TPage,
  TPageFilterProps,
  TPageFiltersSortBy,
  TPageFiltersSortKey,
  TPageNavigationTabs,
} from "@plane/types";
// local imports
import { getDate } from "./datetime";
import { satisfiesDateFilter } from "./filter";

/**
 * @description filters pages based on the page type
 * @param {TPageNavigationTabs} pageType
 * @param {TPage[]} pages
 * @returns {TPage[]}
 */
export const filterPagesByPageType = (pageType: TPageNavigationTabs, pages: TPage[]): TPage[] =>
  pages.filter((page) => {
    if (pageType === "public") return page.access === 0 && !page.archived_at;
    if (pageType === "private") return page.access === 1 && !page.archived_at;
    if (pageType === "archived") return page.archived_at;
    return true;
  });

/**
 * @description orders pages based on their status
 * @param {TPage[]} pages
 * @param {TPageFiltersSortKey | undefined} sortByKey
 * @param {TPageFiltersSortBy} sortByOrder
 * @returns {TPage[]}
 */
export const orderPages = (
  pages: TPage[],
  sortByKey: TPageFiltersSortKey | undefined,
  sortByOrder: TPageFiltersSortBy
): TPage[] => {
  let orderedPages: TPage[] = [];
  if (pages.length === 0 || !sortByKey) return [];

  if (sortByKey === "name") {
    orderedPages = sortBy(pages, [(m) => m.name?.toLowerCase()]);
    if (sortByOrder === "desc") orderedPages = orderedPages.toReversed();
  }
  if (sortByKey === "created_at") {
    orderedPages = sortBy(pages, [(m) => m.created_at]);
    if (sortByOrder === "desc") orderedPages = orderedPages.toReversed();
  }
  if (sortByKey === "updated_at") {
    orderedPages = sortBy(pages, [(m) => m.updated_at]);
    if (sortByOrder === "desc") orderedPages = orderedPages.toReversed();
  }

  return orderedPages;
};

/**
 * @description filters pages based on the filters
 * @param {TPage} page
 * @param {TPageFilterProps | undefined} filters
 * @returns {boolean}
 */
export const shouldFilterPage = (page: TPage, filters: TPageFilterProps | undefined): boolean => {
  let fallsInFilters = true;
  Object.keys(filters ?? {}).forEach((key) => {
    const filterKey = key as keyof TPageFilterProps;
    if (filterKey === "created_by" && filters?.created_by && filters.created_by.length > 0)
      fallsInFilters = fallsInFilters && filters.created_by.includes(`${page.owned_by}`);
    if (filterKey === "created_at" && filters?.created_at && filters.created_at.length > 0) {
      const createdDate = getDate(page.created_at);
      filters?.created_at.forEach((dateFilter) => {
        fallsInFilters = fallsInFilters && !!createdDate && satisfiesDateFilter(createdDate, dateFilter);
      });
    }
  });
  if (filters?.favorites && !page.is_favorite) fallsInFilters = false;

  return fallsInFilters;
};

/**
 * @description returns the name of the project after checking for untitled page
 * @param {string | undefined} name
 * @returns {string}
 */
export const getPageName = (name: string | undefined) => {
  if (name === undefined) return "";
  if (!name || name.trim() === "") return "Untitled";
  return name;
};

export type TPageTree = {
  /** pages shown at the top level, in the order they were given */
  rootIds: string[];
  /** parent page id => its visible child page ids, in the order they were given */
  childIdsByParentId: Record<string, string[]>;
};

/**
 * @description groups pages into a tree, keeping the order of the input list at every level.
 * A page whose parent is not in the list (a private page of someone else, a page in another
 * tab, or an archived parent) is shown at the top level so it never disappears from the list.
 * A parent chain that loops back on itself is cut at the page where the loop is found.
 * @param {Pick<TPage, "id" | "parent">[]} pages
 * @returns {TPageTree}
 */
export const buildPageTree = (pages: Pick<TPage, "id" | "parent">[]): TPageTree => {
  const parentById = new Map<string, string | null>();
  pages.forEach((page) => {
    if (page.id) parentById.set(page.id, page.parent ?? null);
  });

  const isUnderVisibleParent = (pageId: string): boolean => {
    const parentId = parentById.get(pageId);
    if (!parentId || !parentById.has(parentId)) return false;
    // walk up and make sure we reach a root without coming back to this page
    const seen = new Set<string>([pageId]);
    let currentId: string | null | undefined = parentId;
    while (currentId && parentById.has(currentId)) {
      if (seen.has(currentId)) return false;
      seen.add(currentId);
      currentId = parentById.get(currentId);
    }
    return true;
  };

  const tree: TPageTree = { rootIds: [], childIdsByParentId: {} };
  parentById.forEach((parentId, pageId) => {
    if (parentId && isUnderVisibleParent(pageId)) {
      (tree.childIdsByParentId[parentId] ??= []).push(pageId);
    } else tree.rootIds.push(pageId);
  });
  return tree;
};

/**
 * @description returns the ids of every page below pageId in the given pages
 * @param {string} pageId
 * @param {Pick<TPage, "id" | "parent">[]} pages
 * @returns {Set<string>}
 */
export const getPageDescendantIds = (pageId: string, pages: Pick<TPage, "id" | "parent">[]): Set<string> => {
  const childIdsByParentId = new Map<string, string[]>();
  pages.forEach((page) => {
    if (!page.id || !page.parent) return;
    const siblings = childIdsByParentId.get(page.parent) ?? [];
    siblings.push(page.id);
    childIdsByParentId.set(page.parent, siblings);
  });

  const descendantIds = new Set<string>();
  const queue = [...(childIdsByParentId.get(pageId) ?? [])];
  while (queue.length > 0) {
    const currentId = queue.shift() as string;
    if (descendantIds.has(currentId) || currentId === pageId) continue;
    descendantIds.add(currentId);
    queue.push(...(childIdsByParentId.get(currentId) ?? []));
  }
  return descendantIds;
};
