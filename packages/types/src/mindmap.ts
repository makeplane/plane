/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type TMindmapNode = {
  id: string;
  parent_id: string | null;
  text: string;
  position: number;
  module_id: string | null;
  module_unavailable: boolean;
};

export type TMindmapLink = {
  id: string;
  source_id: string;
  target_id: string;
  label: string;
};

export type TMindmap = {
  id: string;
  name: string;
  nodes: TMindmapNode[];
  links: TMindmapLink[];
};

export type TMindmapListItem = {
  id: string;
  name: string;
};
