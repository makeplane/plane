/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// lo que se saca de los menús para que la app quede tan simple como un tablero de trello.
// solo se esconde el acceso: las páginas siguen existiendo y se puede volver a mostrar algo sacándolo de acá

/** opciones del menú del espacio de trabajo que no se usan en la oficina */
export const HIDDEN_WORKSPACE_ITEMS: ReadonlySet<string> = new Set([
  "stickies", // notas
  "drafts", // borradores
  "views", // vistas de todo el espacio
  "analytics", // analíticas: los números están en la pantalla de números del bridge
]);

/** pestañas de cada proyecto que no se usan: los tickets y las vistas de cada equipo alcanzan */
export const HIDDEN_PROJECT_ITEMS: ReadonlySet<string> = new Set(["cycles", "modules", "pages", "intake"]);

export const isShownInWorkspace = (key: string): boolean => !HIDDEN_WORKSPACE_ITEMS.has(key);

export const isShownInProject = (key: string): boolean => !HIDDEN_PROJECT_ITEMS.has(key);
