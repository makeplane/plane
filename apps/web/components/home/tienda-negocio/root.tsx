/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useRef, useState } from "react";
import type { ReactNode } from "react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { DragDropOutline } from "@makeplane/propel/icons";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
// local imports
import type { TBridgeHome } from "./bridge";
import { useBridgeHome } from "./bridge";
import type { TWidgetKey } from "./preferences";
import { useWidgetPreferences } from "./preferences";
import {
  AlertsWidget,
  MyRequestsWidget,
  QuickAccessWidget,
  SolvedWidget,
  UnassignedWidget,
  WeekNumbersWidget,
} from "./widgets";

type Props = {
  workspaceSlug: string;
  userId: string;
};

// los que ocupan todo el ancho; el resto va de a dos por fila
const WIDE = new Set<TWidgetKey>(["quick", "numbers", "solved"]);

// los widgets propios del inicio. los datos salen de tickets-bridge (bridge/home.py). cada uno se puede ocultar y
// acomodar arrastrándolo de la manija (o con las flechas del teclado), y eso queda guardado en el navegador
export function TiendaNegocioWidgets(props: Props) {
  const { workspaceSlug, userId } = props;
  const { t } = useTranslation();
  const { data, error, mutate } = useBridgeHome(userId);
  const { order, hidden, move, moveBy, hide, showAll } = useWidgetPreferences();
  // solo se arrastra desde la manija: así se puede seguir seleccionando texto y tocando links
  const [armed, setArmed] = useState<TWidgetKey | null>(null);
  const [dragging, setDragging] = useState<TWidgetKey | null>(null);
  // evita que dos tarjetas se intercambien una y otra vez mientras el mouse sigue encima
  const lastTarget = useRef<TWidgetKey | null>(null);

  // es un span y no un botón: firefox no deja empezar a arrastrar desde un botón
  const handle = (key: TWidgetKey) => (
    <span
      // oxlint-disable-next-line jsx_a11y/prefer-tag-over-role
      role="button"
      tabIndex={0}
      aria-label={t("drag_to_rearrange")}
      title={t("drag_to_rearrange")}
      className="-ml-1 grid size-6 cursor-grab place-items-center rounded-sm hover:bg-layer-transparent-hover active:cursor-grabbing"
      onPointerDown={() => setArmed(key)}
      onPointerUp={() => setArmed(null)}
      onKeyDown={(event) => {
        if (event.key === "ArrowUp" || event.key === "ArrowLeft") moveBy(key, -1);
        else if (event.key === "ArrowDown" || event.key === "ArrowRight") moveBy(key, 1);
        else return;
        event.preventDefault();
      }}
    >
      <Icon icon={DragDropOutline} tint="placeholder" />
    </span>
  );

  const render = (key: TWidgetKey, home: TBridgeHome): ReactNode => {
    const common = { onHide: () => hide(key), handle: handle(key) };
    switch (key) {
      case "quick":
        return <QuickAccessWidget userId={userId} {...common} />;
      case "numbers":
        return home.numbers && <WeekNumbersWidget data={home.numbers} {...common} />;
      case "my_requests":
        return <MyRequestsWidget workspaceSlug={workspaceSlug} userId={userId} data={home.requests} {...common} />;
      case "unassigned":
        return <UnassignedWidget workspaceSlug={workspaceSlug} data={home.unassigned} {...common} />;
      case "alerts":
        return <AlertsWidget workspaceSlug={workspaceSlug} data={home.alerts} {...common} />;
      case "solved":
        return <SolvedWidget workspaceSlug={workspaceSlug} data={home.solved} {...common} />;
    }
  };

  const finish = () => {
    setDragging(null);
    setArmed(null);
    lastTarget.current = null;
  };

  return (
    <div data-tour="inicio-cuadros" className="flex flex-col gap-3">
      {data ? (
        <div className="grid grid-flow-row-dense grid-cols-1 gap-4 md:grid-cols-2">
          {order
            .filter((key) => !hidden.includes(key))
            .map((key) => {
              const content = render(key, data);
              if (!content) return null;
              return (
                <div
                  key={key}
                  draggable={armed === key}
                  onDragStart={(event) => {
                    event.dataTransfer.effectAllowed = "move";
                    event.dataTransfer.setData("text/plain", key);
                    setDragging(key);
                  }}
                  onDragOver={(event) => {
                    if (!dragging) return;
                    event.preventDefault();
                    if (key === dragging) {
                      lastTarget.current = null;
                    } else if (lastTarget.current !== key) {
                      lastTarget.current = key;
                      move(dragging, key);
                    }
                  }}
                  onDrop={(event) => event.preventDefault()}
                  onDragEnd={finish}
                  className={cn("tn-arrastrable", {
                    "md:col-span-2": WIDE.has(key),
                    "tn-arrastrando": dragging === key,
                  })}
                >
                  {content}
                </div>
              );
            })}
        </div>
      ) : error ? (
        <div className="flex items-center gap-2 text-body-sm-regular text-tertiary">
          <span>{t("home.tn.unavailable")}</span>
          <Button variant="ghost" size="sm" stretch="auto" label={t("common.retry")} onClick={() => void mutate()} />
        </div>
      ) : (
        <Loader className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Loader.Item width="100%" height="140px" />
          <Loader.Item width="100%" height="140px" />
        </Loader>
      )}
      {hidden.length > 0 && (
        <div className="self-start">
          <Button
            variant="ghost"
            size="sm"
            stretch="auto"
            label={t("home.tn.show_hidden", { count: hidden.length })}
            onClick={showAll}
          />
        </div>
      )}
    </div>
  );
}
