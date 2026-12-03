/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { isEqual, pick } from "lodash-es";
// tipos
import type { TIssue } from "@plane/types";

// esperas entre consultas: una automatización suele responder en un segundo, una con ia puede tardar más
const REFRESH_DELAYS_MS = [1500, 3000, 6000, 10000];

// campos que una automatización puede completar apenas se crea el ticket
const AUTOMATED_FIELDS = ["priority", "label_ids", "assignee_ids"] as const;

type TRefreshCreatedIssueParams = {
  getLocalIssue: () => TIssue | undefined;
  fetchIssue: () => Promise<TIssue | undefined>;
  applyChanges: (changes: Partial<TIssue>, issueBeforeUpdate: TIssue) => void;
  delays?: number[];
};

/**
 * @description las automatizaciones por webhook (clasificación, asignación) modifican el ticket instantes después de
 * crearlo, cuando la página ya lo muestra. esta función consulta al servidor unas pocas veces y aplica el primer cambio
 * que encuentra. se frena si mientras tanto la persona edita esos campos o borra el ticket, para no pisar su cambio.
 */
export const refreshCreatedIssue = async (params: TRefreshCreatedIssueParams): Promise<void> => {
  const { getLocalIssue, fetchIssue, applyChanges, delays = REFRESH_DELAYS_MS } = params;
  const initialValues = pick(getLocalIssue(), AUTOMATED_FIELDS);

  for (const delay of delays) {
    // las consultas van una atrás de otra a propósito
    // oxlint-disable-next-line no-await-in-loop
    await new Promise((resolve) => setTimeout(resolve, delay));
    // oxlint-disable-next-line no-await-in-loop
    const serverIssue = await fetchIssue().catch(() => undefined);

    // lee el ticket local después del pedido, porque la persona pudo cambiarlo durante la espera
    const localIssue = getLocalIssue();
    if (!localIssue || !isEqual(pick(localIssue, AUTOMATED_FIELDS), initialValues)) return;
    if (!serverIssue) continue;

    const changes = pick(serverIssue, AUTOMATED_FIELDS);
    if (isEqual(changes, initialValues)) continue;

    applyChanges({ ...changes, updated_at: serverIssue.updated_at }, { ...localIssue });
    return;
  }
};
