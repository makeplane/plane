/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { BoardOutline, ListOutline, TimelineOutline } from "@makeplane/propel/icons";
import type { IBaseLayoutConfig } from "@plane/types";

export const BASE_LAYOUTS: IBaseLayoutConfig[] = [
  {
    key: "list",
    icon: ListOutline,
    label: "Lista",
  },
  {
    key: "kanban",
    icon: BoardOutline,
    label: "Tablero",
  },
  {
    key: "gantt",
    icon: TimelineOutline,
    label: "Gantt",
  },
];
