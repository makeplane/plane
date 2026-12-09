/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import { observer } from "mobx-react";
import { useParams, usePathname } from "next/navigation";
import { Button } from "@makeplane/propel/components/button";
import { useProject } from "@/hooks/store/use-project";
import { useUser, useUserProfile } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
import { CARD_SELECTOR, CHAPTERS, chapterForPath } from "./steps";
import type { TChapterKey, TNextAction } from "./steps";

// el tutorial: oscurece la pantalla y va iluminando una parte por paso. es un solo div con una sombra enorme,
// así el navegador no dibuja nada más que eso mientras está abierto

type TState = { chapter: TChapterKey | "auto"; index: number } | null;

// estado chico y global, así el menú de ayuda lo abre sin pasar nada por props
let current: TState = null;
const listeners = new Set<() => void>();
const setTutorial = (next: TState) => {
  current = next;
  listeners.forEach((listener) => listener());
};
const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

// se abre solo una vez por carga de la página, aunque no se haya podido guardar que ya se vio
let autoStarted = false;

/** abre el tutorial de la pantalla que se está viendo */
export const startTutorial = () => setTutorial({ chapter: "auto", index: 0 });

// cuánto se espera a que aparezca lo que hay que iluminar (la página puede estar cargando)
const WAIT_MS = 2500;
const PADDING = 6;
const CARD_WIDTH = 340;
const GAP = 14;

type TRect = { top: number; left: number; width: number; height: number };

const visibleRect = (element: Element | null): TRect | null => {
  if (!element) return null;
  const rect = element.getBoundingClientRect();
  if (rect.width === 0 && rect.height === 0) return null;
  return { top: rect.top, left: rect.left, width: rect.width, height: rect.height };
};

// el primero que se ve de los que coinciden (hay elementos que existen dos veces, para pantalla chica y grande)
const findTarget = (selector: string) =>
  Array.from(document.querySelectorAll(selector)).find((element) => visibleRect(element)) ?? null;

/** dónde va la tarjeta con la explicación: abajo, arriba, a un costado o en el medio, sin salirse de la pantalla */
const cardPosition = (rect: TRect | null, cardHeight: number) => {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const width = Math.min(CARD_WIDTH, vw - 24);
  const clampLeft = (left: number) => Math.max(12, Math.min(left, vw - width - 12));
  const clampTop = (top: number) => Math.max(12, Math.min(top, vh - cardHeight - 12));
  if (!rect) return { top: (vh - cardHeight) / 2, left: (vw - width) / 2, width };
  const below = rect.top + rect.height + PADDING + GAP;
  if (below + cardHeight < vh) return { top: below, left: clampLeft(rect.left), width };
  const above = rect.top - PADDING - GAP - cardHeight;
  if (above > 0) return { top: above, left: clampLeft(rect.left), width };
  const right = rect.left + rect.width + PADDING + GAP;
  if (right + width < vw) return { top: clampTop(rect.top), left: right, width };
  const left = rect.left - PADDING - GAP - width;
  if (left > 0) return { top: clampTop(rect.top), left, width };
  // ocupa casi toda la pantalla: la explicación va abajo, encima
  return { top: vh - cardHeight - 16, left: (vw - width) / 2, width };
};

export const Tutorial = observer(function Tutorial() {
  const state = useSyncExternalStore(
    subscribe,
    () => current,
    () => null
  );
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const router = useAppRouter();
  const { data: currentUser } = useUser();
  const { data: profile, updateTourCompleted } = useUserProfile();
  const { joinedProjectIds, getProjectById } = useProject();
  const slug = workspaceSlug?.toString() ?? "";

  const [rect, setRect] = useState<TRect | null>(null);
  const [searching, setSearching] = useState(false);
  const [cardHeight, setCardHeight] = useState(200);
  const cardRef = useRef<HTMLDivElement>(null);
  const targetRef = useRef<Element | null>(null);

  // la primera vez que la cuenta entra, se abre solo. queda marcado en el perfil de plane, no en el navegador
  useEffect(() => {
    if (autoStarted || !slug || !profile?.id || profile.is_tour_completed !== false || current !== null) return;
    autoStarted = true;
    startTutorial();
  }, [profile?.id, profile?.is_tour_completed, slug]);

  // "auto" se resuelve con la página de ahora
  const chapterKey: TChapterKey | null = state
    ? state.chapter === "auto"
      ? chapterForPath(pathname ?? "", slug)
      : state.chapter
    : null;
  const chapter = chapterKey ? CHAPTERS[chapterKey] : null;
  const step = chapter && state ? chapter.steps[state.index] : undefined;
  const isLast = !!chapter && !!state && state.index === chapter.steps.length - 1;

  const close = useCallback(() => {
    setTutorial(null);
    if (profile?.id && !profile.is_tour_completed) void updateTourCompleted().catch(() => undefined);
  }, [profile?.id, profile?.is_tour_completed, updateTourCompleted]);

  const go = useCallback(
    (index: number) => {
      if (!chapterKey) return;
      setTutorial({ chapter: chapterKey, index });
    },
    [chapterKey]
  );

  // busca lo que hay que iluminar; si es opcional y no aparece, pasa al siguiente (o vuelve, si se iba para atrás)
  const direction = useRef(1);
  useEffect(() => {
    if (!state || !chapter || !step) return;
    targetRef.current = null;
    setRect(null);
    if (!step.target) return;
    const selector = step.target;
    setSearching(true);
    const started = Date.now();
    const timer = window.setInterval(() => {
      const element = findTarget(selector);
      if (element) {
        window.clearInterval(timer);
        setSearching(false);
        const box = element.getBoundingClientRect();
        if (box.top < 0 || box.bottom > window.innerHeight) element.scrollIntoView({ block: "center" });
        targetRef.current = element;
        setRect(visibleRect(element));
        return;
      }
      if (Date.now() - started < WAIT_MS) return;
      window.clearInterval(timer);
      setSearching(false);
      if (!step.optional) return;
      const next = state.index + direction.current;
      if (next >= 0 && next < chapter.steps.length) setTutorial({ chapter: chapterKey!, index: next });
      else if (next < 0) setTutorial({ chapter: chapterKey!, index: 0 });
    }, 100);
    return () => window.clearInterval(timer);
    // oxlint-disable-next-line eslint-plugin-react-hooks/exhaustive-deps
  }, [state?.index, chapterKey, pathname]);

  // si la página se mueve, la luz la sigue. un cálculo por cuadro como mucho
  useEffect(() => {
    if (!state) return;
    let frame = 0;
    const follow = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => setRect(visibleRect(targetRef.current)));
    };
    window.addEventListener("resize", follow);
    window.addEventListener("scroll", follow, { capture: true, passive: true });
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", follow);
      window.removeEventListener("scroll", follow, { capture: true });
    };
  }, [state]);

  useLayoutEffect(() => {
    if (cardRef.current) setCardHeight(cardRef.current.offsetHeight);
  }, [step, rect]);

  const continueWith = useCallback(
    (action: TNextAction, next: TChapterKey) => {
      direction.current = 1;
      if (action === "ir-al-tablero") {
        // el proyecto Tickets o, si no está, el primero
        const projectId =
          joinedProjectIds.find((id) => getProjectById(id)?.name?.toLowerCase() === "tickets") ?? joinedProjectIds[0];
        if (!projectId) return setTutorial({ chapter: "tu-trabajo", index: 0 });
        router.push(`/${slug}/projects/${projectId}/issues/`);
      } else if (action === "abrir-tarjeta") {
        const card = findTarget(CARD_SELECTOR);
        const link = card?.tagName === "A" ? card : card?.querySelector("a");
        if (!(link instanceof HTMLElement)) return setTutorial({ chapter: "tu-trabajo", index: 0 });
        link.click();
      } else if (currentUser?.id) {
        router.push(`/${slug}/profile/${currentUser.id}/`);
      }
      setTutorial({ chapter: next, index: 0 });
    },
    [joinedProjectIds, getProjectById, router, slug, currentUser?.id]
  );

  const forward = useCallback(() => {
    if (!state || !chapter) return;
    direction.current = 1;
    if (!isLast) return go(state.index + 1);
    if (chapter.next) return continueWith(chapter.next.action, chapter.next.chapter);
    close();
  }, [state, chapter, isLast, go, continueWith, close]);

  const back = useCallback(() => {
    if (!state || state.index === 0) return;
    direction.current = -1;
    go(state.index - 1);
  }, [state, go]);

  useEffect(() => {
    if (!state) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") close();
      else if (event.key === "ArrowRight") forward();
      else if (event.key === "ArrowLeft") back();
      else return;
      event.preventDefault();
      event.stopPropagation();
    };
    window.addEventListener("keydown", onKey, { capture: true });
    return () => window.removeEventListener("keydown", onKey, { capture: true });
  }, [state, close, forward, back]);

  if (!state || !chapter || !step || typeof document === "undefined") return null;
  // mientras busca lo que hay que iluminar, no muestra nada a medias
  if (searching && !rect) return createPortal(<div className="fixed inset-0 z-[9999]" />, document.body);

  const position = cardPosition(rect, cardHeight);
  const total = chapter.steps.length;

  return createPortal(
    <div className="fixed inset-0 z-[9999]" role="dialog" aria-modal="true" aria-labelledby="tn-tutorial-titulo">
      {rect ? (
        <div
          aria-hidden
          className="pointer-events-none fixed rounded-[10px] ring-2 ring-white/70 transition-[top,left,width,height] duration-200 ease-out"
          style={{
            top: rect.top - PADDING,
            left: rect.left - PADDING,
            width: rect.width + PADDING * 2,
            height: rect.height + PADDING * 2,
            boxShadow: "0 0 0 200vmax rgb(12 10 24 / 0.62)",
          }}
        />
      ) : (
        <div aria-hidden className="fixed inset-0 bg-[rgb(12_10_24/0.62)]" />
      )}

      <div
        ref={cardRef}
        className="fixed flex flex-col gap-3 rounded-xl border border-subtle-1 bg-surface-1 p-4 shadow-raised-200"
        style={{ top: position.top, left: position.left, width: position.width }}
      >
        <div className="flex items-center justify-between gap-2">
          <span className="text-caption-md-medium tracking-wide text-accent-primary uppercase">{chapter.title}</span>
          <span className="text-caption-md-regular text-tertiary tabular-nums">
            {state.index + 1} / {total}
          </span>
        </div>
        <div className="flex flex-col gap-1">
          <h2 id="tn-tutorial-titulo" className="text-body-md-medium text-primary">
            {step.title}
          </h2>
          <p className="text-body-sm-regular text-secondary">{step.body}</p>
        </div>
        <div className="flex gap-1" aria-hidden>
          {chapter.steps.map((s, i) => (
            <span
              key={s.title}
              className={
                i <= state.index ? "h-1 flex-1 rounded-full bg-accent-primary" : "h-1 flex-1 rounded-full bg-layer-3"
              }
            />
          ))}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          {isLast && !chapter.next ? (
            <span />
          ) : (
            <button type="button" className="text-body-xs-medium text-tertiary hover:text-primary" onClick={close}>
              Cerrar
            </button>
          )}
          <div className="ml-auto flex flex-wrap justify-end gap-2">
            {state.index > 0 && (
              <Button type="button" variant="secondary" size="sm" stretch="auto" label="Anterior" onClick={back} />
            )}
            {isLast && chapter.next && (
              <Button type="button" variant="secondary" size="sm" stretch="auto" label="Terminar" onClick={close} />
            )}
            <Button
              type="button"
              variant="primary"
              size="sm"
              stretch="auto"
              label={isLast ? (chapter.next?.label ?? "Terminar") : "Siguiente"}
              onClick={forward}
            />
          </div>
        </div>
      </div>
    </div>,
    document.body
  );
});
