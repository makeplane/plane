/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR, { mutate } from "swr";
import { portfolioService } from "@/services/bih-portfolio.service";

const listKey = (slug: string) => `BIH_PORTFOLIOS_${slug}`;
const detailKey = (id: string) => `BIH_PORTFOLIO_${id}`;
const projectKey = (projectId: string) => `BIH_PORTFOLIO_PROJECT_${projectId}`;

export const usePortfolios = (slug: string | undefined) =>
  useSWR(slug ? listKey(slug) : null, slug ? () => portfolioService.list(slug) : null);

export const usePortfolio = (slug: string | undefined, id: string | undefined) =>
  useSWR(slug && id ? detailKey(id) : null, slug && id ? () => portfolioService.retrieve(slug, id) : null);

export const usePortfolioProjectDetail = (slug: string | undefined, projectId: string | null | undefined) =>
  useSWR(
    slug && projectId ? projectKey(projectId) : null,
    slug && projectId ? () => portfolioService.retrieveProject(slug, projectId) : null
  );

/** Revalidate after any write. Pass the ids that were touched; the list is always refreshed. */
export const mutatePortfolios = async (slug: string, ids: { portfolioId?: string; projectId?: string } = {}) => {
  await Promise.all([
    mutate(listKey(slug)),
    ids.portfolioId ? mutate(detailKey(ids.portfolioId)) : undefined,
    ids.projectId ? mutate(projectKey(ids.projectId)) : undefined,
  ]);
};
