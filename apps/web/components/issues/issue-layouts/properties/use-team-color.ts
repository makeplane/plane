/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { CSSProperties } from "react";
// plane imports
import { getTicketTeamColor } from "@plane/blocks/work-item-properties";
// hooks
import { useLabel } from "@/hooks/store/use-label";

// el color del equipo se mezcla con el fondo del tema, así se lee igual en claro y en oscuro
const CARD_CLASSNAME =
  "border-[color-mix(in_srgb,var(--color-equipo)_45%,transparent)] bg-[color-mix(in_srgb,var(--color-equipo)_10%,var(--background-color-layer-2))] hover:border-(--color-equipo)";
const ROW_CLASSNAME =
  "bg-[color-mix(in_srgb,var(--color-equipo)_8%,transparent)] hover:bg-[color-mix(in_srgb,var(--color-equipo)_16%,transparent)]";

type TTeamColor = { style?: CSSProperties; cardClassName?: string; rowClassName?: string };

// el color sale de la etiqueta del equipo: para cambiarlo, se edita el color de esa etiqueta en plane
/** estilos que pintan un ticket con el color de su equipo. sin equipo no devuelve nada y queda como lo dibuja plane. */
export const useTeamColor = (labelIds: string[] | undefined): TTeamColor => {
  const { labelMap } = useLabel();
  const color = getTicketTeamColor((labelIds ?? []).flatMap((id) => labelMap[id] ?? []));
  if (!color) return {};

  return {
    style: { "--color-equipo": color } as CSSProperties,
    cardClassName: CARD_CLASSNAME,
    rowClassName: ROW_CLASSNAME,
  };
};
