/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// etiquetas que crea tickets-bridge (config.yaml). si ahí cambian los prefijos o los avisos, cambiarlos también acá
const TEAM_PREFIX = "Equipo:";
const ALERT_NAMES = ["Sin atender", "Faltan datos"];
const PREFIX_ORDER = [TEAM_PREFIX, "Tipo:", "Tiempo:", "Dificultad:"];
// "Dificultad: 3" se deja entero, porque un "3" suelto no se entiende
const REMOVABLE_PREFIXES = [TEAM_PREFIX, "Tipo:", "Tiempo:"];

type TTicketLabel = { name: string; color?: string | null };

/** posición de la etiqueta: avisos, equipo, tipo, tiempo, dificultad y al final las que creó la gente. */
const getRank = (name: string): number => {
  const alertIndex = ALERT_NAMES.indexOf(name);
  if (alertIndex !== -1) return alertIndex;
  const prefixIndex = PREFIX_ORDER.findIndex((prefix) => name.startsWith(prefix));
  return ALERT_NAMES.length + (prefixIndex === -1 ? PREFIX_ORDER.length : prefixIndex);
};

// si en config.yaml cambian los prefijos (equipo:, tipo:) o los nombres de los avisos, hay que cambiarlos acá también
/** ordena las etiquetas de un ticket de la más a la menos importante, sin tocar la lista original. */
export const sortTicketLabels = <T extends TTicketLabel>(labels: readonly T[]): T[] =>
  labels.toSorted((a, b) => getRank(a.name) - getRank(b.name));

/** nombre corto para mostrar en la tarjeta: "Equipo: Marketing" pasa a "Marketing". */
export const getTicketLabelShortName = (name: string): string => {
  const prefix = REMOVABLE_PREFIXES.find((candidate) => name.startsWith(candidate));
  return (prefix && name.slice(prefix.length).trim()) || name;
};

/** color de la etiqueta de equipo, o undefined si el ticket no tiene equipo. */
export const getTicketTeamColor = (labels: readonly TTicketLabel[]): string | undefined =>
  labels.find((label) => label.name.startsWith(TEAM_PREFIX))?.color || undefined;
