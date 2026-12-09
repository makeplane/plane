/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";

// puerto de tickets-bridge, que corre en la misma máquina que plane
const BRIDGE_PORT = 8090;
const REFRESH_MS = 60_000;

export type TBridgeLink = { ref: string; url: string; name: string };

export type TBridgeHome = {
  form: boolean;
  requests: (TBridgeLink & { status: string; open: boolean; assignees: string[]; joined: boolean })[];
  unassigned: (TBridgeLink & { waiting: string })[];
  alerts: (TBridgeLink & { reminders: number })[];
  numbers: {
    entered: number;
    resolved: number;
    still_open: number;
    usual_time: string;
    first_response: string;
    satisfied: string;
  } | null;
  solved: (TBridgeLink & { how: string })[];
};

/** dirección de una página de tickets-bridge, en la misma máquina desde la que se abrió plane */
export const bridgeUrl = (path = "/") =>
  `${window.location.protocol}//${window.location.hostname}:${BRIDGE_PORT}${path}`;

/** los datos de los widgets del inicio (bridge/home.py). se actualizan solos cada minuto */
export const useBridgeHome = (userId: string) =>
  useSWR<TBridgeHome>(
    `TN_HOME_${userId}`,
    async () => {
      const response = await fetch(bridgeUrl(`/inicio?persona=${encodeURIComponent(userId)}`));
      if (!response.ok) throw new Error(`tickets-bridge respondió ${response.status}`);
      return (await response.json()) as TBridgeHome;
    },
    { refreshInterval: REFRESH_MS, revalidateOnFocus: true }
  );
