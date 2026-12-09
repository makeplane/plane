/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { observer } from "mobx-react";
import useSWR from "swr";
import { setToast } from "@plane/blocks/toast";
import { Button } from "@makeplane/propel/components/button";
import { AiStar1Outline } from "@makeplane/propel/icons";
import { bridgeUrl } from "@/components/home/tienda-negocio/bridge";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";

// cada cuánto se pregunta cómo viene. el bridge mira a la ia cada 3 segundos
const CHECK_MS = 2_500;
// lo normal es entre medio minuto y dos; pasado esto se avisa que está tardando
const SLOW_SECONDS = 150;
// si en este tiempo no cambió nada, se avisa que no avanza (puede estar pensando una respuesta larga)
const STALL_SECONDS = 60;
// cuántas consultas seguidas pueden fallar antes de dar por perdida la conexión con el bridge
const MAX_MISSES = 4;

type TState = "idle" | "working" | "done" | "error";
type TSolutionStatus = { state: TState; message: string; steps?: number; doing?: string; seconds?: number };

// manda la cookie de la sesión de plane: con eso tickets-bridge sabe quién lo pidió
const bridgeFetch = async (path: string, method: "GET" | "POST" = "GET") => {
  const response = await fetch(bridgeUrl(path), { method, credentials: "include" });
  return { ok: response.ok, data: (await response.json()) as TSolutionStatus & { enabled?: boolean } };
};

const STAGES = ["Leer el ticket", "Buscar en el código", "Escribir la propuesta"];

// en qué etapa está, según lo que cuenta el bridge
const stageOf = (doing: string) => {
  if (!doing || doing.startsWith("Leyendo el ticket")) return 0;
  if (doing.startsWith("Escribiendo")) return 2;
  return 1;
};

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

type TProgress = { steps: number; doing: string; seconds: number; changedAt: number };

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
  const [state, setState] = useState<TState>("idle");
  const [error, setError] = useState("");
  const [progress, setProgress] = useState<TProgress>({ steps: 0, doing: "", seconds: 0, changedAt: Date.now() });
  const [hidden, setHidden] = useState(false);
  const [, tick] = useState(0);
  const misses = useRef(0);
  // el estado de recién, para saber si se lo vio trabajando desde acá sin depender de un render
  const current = useRef<TState>("idle");
  current.current = state;
  const { data: available } = useSWR(
    "TN_SOLUTION_ENABLED",
    async () => (await bridgeFetch("/solucion")).data.enabled === true,
    { revalidateOnFocus: false, shouldRetryOnError: false }
  );

  const fail = useCallback((message: string) => {
    setState("error");
    setError(message);
    setHidden(false);
  }, []);

  const apply = useCallback(
    (data: TSolutionStatus) => {
      if (data.state === "working") {
        setState("working");
        setProgress((before) => {
          const steps = data.steps ?? 0;
          const doing = data.doing ?? "";
          const changed = steps !== before.steps || doing !== before.doing;
          // los segundos los cuenta el bridge: si se recarga la página, el reloj sigue donde iba
          return { steps, doing, seconds: data.seconds ?? 0, changedAt: changed ? Date.now() : before.changedAt };
        });
        return;
      }
      // solo se avisa si se lo vio trabajando desde acá; si ya estaba listo al abrir el ticket, no
      if (current.current !== "working") return;
      if (data.state === "error") {
        fail(data.message);
        return;
      }
      if (data.state === "idle") {
        // el servicio se reinició en el medio y el pedido se perdió
        fail("Se cortó el pedido porque se reinició el servicio de tickets. Probá de nuevo.");
        return;
      }
      setState("idle");
      if (projectId) void fetchComments(workspaceSlug, projectId, issueId);
      setToast({
        type: "success",
        title: "Llegó la solución sugerida",
        message: "Quedó como comentario en el ticket.",
      });
    },
    [fail, fetchComments, issueId, projectId, workspaceSlug]
  );

  const check = useCallback(async () => {
    try {
      const { data } = await bridgeFetch(`/solucion/${issueId}`);
      misses.current = 0;
      apply(data);
    } catch {
      misses.current += 1;
      if (misses.current >= MAX_MISSES)
        fail("Se perdió la conexión con el servicio de tickets. Probá de nuevo en un rato.");
    }
  }, [apply, fail, issueId]);

  // al abrir el ticket: si alguien ya la pidió, se muestra cómo viene
  useEffect(() => {
    if (!available) return;
    setState("idle");
    setError("");
    void bridgeFetch(`/solucion/${issueId}`)
      .then(({ data }) => data.state === "working" && apply(data))
      .catch(() => undefined);
  }, [available, issueId, apply]);

  // mientras trabaja: se pregunta cómo viene y el reloj avanza cada segundo
  useEffect(() => {
    if (state !== "working") return;
    const asking = window.setInterval(() => void check(), CHECK_MS);
    const ticking = window.setInterval(() => {
      setProgress((before) => ({ ...before, seconds: before.seconds + 1 }));
      tick((n) => n + 1);
    }, 1_000);
    return () => {
      window.clearInterval(asking);
      window.clearInterval(ticking);
    };
  }, [state, check]);

  if (!available || !projectId) return null;

  const ask = async () => {
    setError("");
    try {
      const { ok, data } = await bridgeFetch(`/solucion/${issueId}`, "POST");
      if (!ok) {
        fail(data.message);
        return;
      }
      misses.current = 0;
      setHidden(false);
      setProgress({ steps: 0, doing: "Leyendo el ticket", seconds: 0, changedAt: Date.now() });
      setState("working");
    } catch {
      fail("No responde el servicio de tickets. Probá de nuevo en un rato.");
    }
  };

  const working = state === "working";
  const showPanel = !hidden && (working || state === "error");

  return (
    <span data-tour="pedir-solucion" className="inline-flex">
      <Button
        type="button"
        variant="ghost"
        size="sm"
        stretch="auto"
        icon={<AiStar1Outline className={working ? "size-3.5 animate-pulse text-accent-primary" : "size-3.5"} />}
        label={working ? `Pensando · ${clock(progress.seconds)}` : "Pedir solución"}
        onClick={() => (working ? setHidden(false) : void ask())}
      />
      {showPanel &&
        createPortal(
          <SolutionPanel
            working={working}
            error={error}
            progress={progress}
            onRetry={() => void ask()}
            onClose={() => (working ? setHidden(true) : setState("idle"))}
          />,
          document.body
        )}
    </span>
  );
});

type TPanelProps = {
  working: boolean;
  error: string;
  progress: TProgress;
  onRetry: () => void;
  onClose: () => void;
};

// la tarjeta de abajo a la derecha: qué está haciendo la ia, o por qué no se pudo
function SolutionPanel(props: TPanelProps) {
  const { working, error, progress, onRetry, onClose } = props;
  const stage = stageOf(progress.doing);
  const still = Math.floor((Date.now() - progress.changedAt) / 1000);
  const note =
    progress.seconds >= SLOW_SECONDS
      ? "Está tardando más de lo normal, pero sigue trabajando. Si pasa de 10 minutos se corta sola."
      : still >= STALL_SECONDS
        ? "Está pensando la respuesta. Puede tardar un poco más."
        : "Suele tardar entre 30 segundos y 2 minutos. Podés seguir usando Plane: te avisamos cuando llegue.";

  return (
    <div
      data-tn-solido
      role="status"
      aria-live="polite"
      className="shadow-lg fixed right-5 bottom-5 z-30 w-80 rounded-lg border border-subtle-1 bg-surface-1 p-4"
    >
      <div className="flex items-center gap-2">
        <AiStar1Outline
          className={
            working ? "size-4 shrink-0 animate-pulse text-accent-primary" : "size-4 shrink-0 text-danger-primary"
          }
        />
        <p className="flex-1 text-body-sm-semibold text-primary">
          {working ? "La IA está buscando una solución" : "No se pudo pedir la solución"}
        </p>
        {working && (
          <span className="text-caption-md-regular text-tertiary tabular-nums">{clock(progress.seconds)}</span>
        )}
        <button
          type="button"
          onClick={onClose}
          aria-label={working ? "Ocultar (sigue trabajando)" : "Cerrar"}
          title={working ? "Ocultar (sigue trabajando)" : "Cerrar"}
          className="-mr-1 grid size-6 place-items-center rounded-sm text-tertiary hover:bg-layer-1 hover:text-primary"
        >
          ×
        </button>
      </div>

      {working ? (
        <>
          <ol className="mt-3 flex gap-1.5">
            {STAGES.map((name, index) => (
              <li key={name} className="flex-1">
                <div
                  className={`h-1 rounded-full ${
                    index < stage
                      ? "bg-accent-primary"
                      : index === stage
                        ? "animate-pulse bg-accent-primary"
                        : "bg-layer-2"
                  }`}
                />
                <p className={`mt-1 text-caption-sm-regular ${index === stage ? "text-primary" : "text-tertiary"}`}>
                  {name}
                </p>
              </li>
            ))}
          </ol>
          <p className="mt-3 truncate text-body-xs-regular text-secondary" title={progress.doing}>
            {progress.doing || "Leyendo el ticket"}
            {progress.steps > 0 && <span className="text-tertiary"> · paso {progress.steps}</span>}
          </p>
          <p className="mt-2 text-caption-sm-regular text-tertiary">{note}</p>
        </>
      ) : (
        <>
          <p className="mt-2 text-body-xs-regular text-secondary">{error}</p>
          <div className="mt-3 flex justify-end gap-2">
            <Button type="button" variant="ghost" size="sm" stretch="auto" label="Cerrar" onClick={onClose} />
            <Button
              type="button"
              variant="primary"
              size="sm"
              stretch="auto"
              label="Probar de nuevo"
              onClick={onRetry}
            />
          </div>
        </>
      )}
    </div>
  );
}
