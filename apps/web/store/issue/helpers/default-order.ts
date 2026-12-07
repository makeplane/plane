/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// tipos
import type { IIssueDisplayFilterOptions } from "@plane/types";

// los urgentes van arriba. si alguien elige otro orden en display > order by, se respeta el suyo
/**
 * @description ordena por prioridad (urgente arriba) a quien nunca tocó cómo ve el proyecto. el servidor crea esas
 * preferencias sin la clave "calendar" y la web la agrega la primera vez que guarda un cambio: si está, la persona ya
 * eligió su vista y se respeta su orden.
 */
export const withDefaultPriorityOrder = (
  displayFilters: IIssueDisplayFilterOptions | undefined
): IIssueDisplayFilterOptions =>
  displayFilters?.calendar ? displayFilters : { ...displayFilters, order_by: "-priority" };
