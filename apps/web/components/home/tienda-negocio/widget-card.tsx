/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import Link from "next/link";
// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { HideOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";

type Props = {
  title: string;
  count?: number;
  action?: ReactNode;
  onHide: () => void;
  // la manija para arrastrarlo, la pone root.tsx
  handle?: ReactNode;
  className?: string;
  children: ReactNode;
};

/** la tarjeta de cada widget: manija para moverla, título, cantidad, un link opcional y el botón para ocultarla */
export function WidgetCard(props: Props) {
  const { title, count, action, onHide, handle, className, children } = props;
  const { t } = useTranslation();

  return (
    <section
      className={cn("tn-widget flex h-full flex-col gap-3 rounded-lg border border-subtle bg-surface-1 p-4", className)}
    >
      <header className="flex items-center gap-2">
        {handle}
        <h3 className="text-body-sm-semibold text-secondary">{title}</h3>
        {count !== undefined && count > 0 && (
          <span className="rounded-full bg-layer-1 px-2 text-caption-md-medium text-tertiary">{count}</span>
        )}
        <div className="ml-auto flex items-center gap-1">
          {action}
          <IconButton
            variant="ghost"
            size="xs"
            aria-label={t("home.tn.hide")}
            icon={<Icon icon={HideOutline} tint="placeholder" />}
            onClick={onHide}
          />
        </div>
      </header>
      {children}
    </section>
  );
}

/** una fila con el número del ticket y su título, que abre el ticket en plane sin recargar la página */
export function TicketLine(props: {
  workspaceSlug: string;
  ticket: { ref: string; name: string };
  detail?: ReactNode;
}) {
  const { workspaceSlug, ticket, detail } = props;
  return (
    <li>
      <Link
        href={`/${workspaceSlug}/browse/${ticket.ref}/`}
        className="tn-fila -mx-2 flex flex-col gap-0.5 rounded-md px-2 py-1.5 hover:bg-layer-transparent-hover"
      >
        <span className="flex min-w-0 items-baseline gap-2 text-body-sm-regular text-primary">
          <span className="shrink-0 text-caption-md-medium text-tertiary">{ticket.ref}</span>
          <span className="truncate">{ticket.name}</span>
        </span>
        {detail && <span className="text-caption-md-regular text-tertiary">{detail}</span>}
      </Link>
    </li>
  );
}

/** texto suave para cuando el widget no tiene nada que mostrar */
export function WidgetEmpty(props: { children: ReactNode }) {
  return <p className="py-2 text-body-sm-regular text-tertiary">{props.children}</p>;
}
