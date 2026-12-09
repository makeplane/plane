/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { setToast } from "@plane/blocks/toast";
import { Button } from "@makeplane/propel/components/button";
import { AiStar1Outline } from "@makeplane/propel/icons";
import { bridgeUrl } from "@/components/home/tienda-negocio/bridge";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";

// cada cuánto se pregunta si la ia ya terminó. tarda entre medio minuto y unos minutos
const CHECK_MS = 5_000;

type TSolutionStatus = { state: "idle" | "working" | "done" | "error"; message: string };

// manda la cookie de la sesión de plane: con eso tickets-bridge sabe quién lo pidió
const bridgeFetch = async (path: string, method: "GET" | "POST" = "GET") => {
  const response = await fetch(bridgeUrl(path), { method, credentials: "include" });
  return { ok: response.ok, data: (await response.json()) as TSolutionStatus & { enabled?: boolean } };
};

type Props = {
  workspaceSlug: string;
  projectId?: string;
  issueId: string;
};

// el botón pedir solución, arriba del cuadro de comentarios. lo hace tickets-bridge con opencode (bridge/solution.py)
/** la ia lee el ticket y el código y deja una propuesta como comentario. si el bridge no lo tiene activado, no se ve */
export const AskSolution = observer(function AskSolution(props: Props) {
  const { workspaceSlug, projectId, issueId } = props;
  const { fetchComments } = useIssueDetail();
  const [working, setWorking] = useState(false);
  const { data: available } = useSWR(
    "TN_SOLUTION_ENABLED",
    async () => (await bridgeFetch("/solucion")).data.enabled === true,
    { revalidateOnFocus: false, shouldRetryOnError: false }
  );

  const check = useCallback(async () => {
    const { data } = await bridgeFetch(`/solucion/${issueId}`);
    if (data.state === "working") return;
    setWorking(false);
    if (data.state === "done" && projectId) {
      void fetchComments(workspaceSlug, projectId, issueId);
      setToast({
        type: "success",
        title: "Llegó la solución sugerida",
        message: "Quedó como comentario en el ticket.",
      });
    }
    if (data.state === "error") setToast({ type: "error", title: "No se pudo", message: data.message });
  }, [fetchComments, issueId, projectId, workspaceSlug]);

  // si alguien ya la pidió para este ticket, se muestra que está en camino
  useEffect(() => {
    if (!available) return;
    void bridgeFetch(`/solucion/${issueId}`)
      .then(({ data }) => setWorking(data.state === "working"))
      .catch(() => undefined);
  }, [available, issueId]);

  useEffect(() => {
    if (!working) return;
    const timer = window.setInterval(() => void check().catch(() => undefined), CHECK_MS);
    return () => window.clearInterval(timer);
  }, [working, check]);

  if (!available || !projectId) return null;

  const ask = async () => {
    try {
      const { ok, data } = await bridgeFetch(`/solucion/${issueId}`, "POST");
      if (!ok) {
        setToast({ type: "error", title: "No se pudo pedir", message: data.message });
        return;
      }
      setWorking(true);
      setToast({ type: "info", title: "Pedida", message: data.message });
    } catch {
      setToast({ type: "error", title: "No se pudo pedir", message: "No responde tickets-bridge." });
    }
  };

  return (
    <span data-tour="pedir-solucion" className="inline-flex">
      <Button
        type="button"
        variant="ghost"
        size="sm"
        stretch="auto"
        icon={<AiStar1Outline className="size-3.5" />}
        label={working ? "La IA está pensando…" : "Pedir solución"}
        loading={working}
        disabled={working}
        onClick={() => void ask()}
      />
    </span>
  );
});
