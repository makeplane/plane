/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
import { ClockOutline, HourglassOutline } from "@makeplane/propel/icons";
import { cn } from "@plane/utils";
import { bridgeUrl } from "@/components/home/tienda-negocio/bridge";

// lo calcula tickets-bridge (bridge/board.py) con las horas de trabajo y los límites de config.yaml
type TLimit = { level: "ok" | "soon" | "late"; text: string };
type TTicketTimes = { limit?: TLimit; still?: string };
type TBoardTimes = { tickets: Record<string, TTicketTimes> };

const REFRESH_MS = 60_000;

const LIMIT_CLASSNAME: Record<TLimit["level"], string> = {
  ok: "border-subtle-1 text-tertiary",
  soon: "border-transparent bg-warning-subtle text-warning-primary",
  late: "border-transparent bg-danger-subtle text-danger-primary",
};

// una sola consulta para todas las tarjetas: swr la comparte. si el bridge no anda, las tarjetas quedan como siempre
const useBoardTimes = () =>
  useSWR<TBoardTimes>(
    "TN_BOARD_TIMES",
    async () => {
      const response = await fetch(bridgeUrl("/tablero"));
      if (!response.ok) throw new Error(`tickets-bridge respondió ${response.status}`);
      return (await response.json()) as TBoardTimes;
    },
    { refreshInterval: REFRESH_MS, revalidateOnFocus: true, shouldRetryOnError: false }
  );

/** cuánto le queda al ticket para su límite y si lleva días sin cambios */
export const useTicketTimes = (issueId: string | undefined): TTicketTimes => {
  const { data } = useBoardTimes();
  return (issueId && data?.tickets[issueId]) || {};
};

/** la tarjeta quieta se ve apagada, hasta que se le pasa el mouse */
export const STILL_CARD_CLASSNAME = "opacity-70 saturate-50 hover:opacity-100 hover:saturate-100";

type Props = { times: TTicketTimes; className?: string };

/** las marcas de tiempo de una tarjeta o una fila del tablero */
export function TicketTimes({ times, className }: Props) {
  const { limit, still } = times;
  if (!limit && !still) return null;

  const pill = "flex h-5 items-center gap-1 rounded-sm border px-1.5 text-caption-sm-medium whitespace-nowrap";
  return (
    <div className={cn("flex flex-wrap items-center gap-1.5", className)}>
      {limit && (
        <span className={cn(pill, LIMIT_CLASSNAME[limit.level])} title="Tiempo para resolverlo según la prioridad">
          <ClockOutline className="size-3 shrink-0" />
          {limit.text}
        </span>
      )}
      {still && (
        <span className={cn(pill, "border-subtle-1 text-tertiary")} title="Nadie lo tocó en este tiempo">
          <HourglassOutline className="size-3 shrink-0" />
          {still}
        </span>
      )}
    </div>
  );
}
