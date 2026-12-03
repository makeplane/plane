/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getTicketLabelShortName, getTicketTeamColor, sortTicketLabels } from "./ticket-labels";

const label = (name: string, color = "#000000") => ({ name, color });

describe("sortTicketLabels", () => {
  it("pone los avisos primero y las etiquetas de la gente al final", () => {
    const labels = [
      "Navidad",
      "Dificultad: 3",
      "Tiempo: 1 día",
      "Faltan datos",
      "Tipo: Error",
      "Equipo: Marketing",
      "Sin atender",
    ].map((name) => label(name));

    expect(sortTicketLabels(labels).map(({ name }) => name)).toEqual([
      "Sin atender",
      "Faltan datos",
      "Equipo: Marketing",
      "Tipo: Error",
      "Tiempo: 1 día",
      "Dificultad: 3",
      "Navidad",
    ]);
  });

  it("respeta el orden original entre etiquetas del mismo tipo", () => {
    const labels = [label("Zeta"), label("Alfa")];
    expect(sortTicketLabels(labels)).toEqual(labels);
  });
});

describe("getTicketLabelShortName", () => {
  it.each([
    ["Equipo: Atención al cliente", "Atención al cliente"],
    ["Tipo: Error", "Error"],
    ["Tiempo: 2 semanas o más", "2 semanas o más"],
    ["Dificultad: 3", "Dificultad: 3"],
    ["Sin atender", "Sin atender"],
    ["Equipo:", "Equipo:"],
  ])("%s se muestra como %s", (name, shortName) => {
    expect(getTicketLabelShortName(name)).toBe(shortName);
  });
});

describe("getTicketTeamColor", () => {
  it("usa el color de la etiqueta de equipo", () => {
    expect(getTicketTeamColor([label("Tipo: Error", "#ef4444"), label("Equipo: Desarrollo", "#3b82f6")])).toBe(
      "#3b82f6"
    );
  });

  it("no devuelve color si el ticket no tiene equipo", () => {
    expect(getTicketTeamColor([label("Tipo: Error", "#ef4444")])).toBeUndefined();
    expect(getTicketTeamColor([label("Equipo: Desarrollo", "")])).toBeUndefined();
  });
});
