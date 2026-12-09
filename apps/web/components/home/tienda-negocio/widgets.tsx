/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
// plane imports
import { BookClosedOutline, InboxOutline, SendOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
// local imports
import type { TBridgeHome } from "./bridge";
import { bridgeUrl } from "./bridge";
import { TicketLine, WidgetCard, WidgetEmpty } from "./widget-card";

type TCardProps = { onHide: () => void; handle?: ReactNode };
type TDataProps<K extends keyof TBridgeHome> = TCardProps & { workspaceSlug: string; data: TBridgeHome[K] };

const externalLink = { target: "_blank", rel: "noopener noreferrer" } as const;

// accesos rápidos a las páginas del bridge: formulario, mis pedidos y ayuda
export function QuickAccessWidget(props: TCardProps & { userId: string }) {
  const { onHide, userId } = props;
  const { t } = useTranslation();
  const items = [
    { key: "request", href: bridgeUrl("/"), icon: SendOutline },
    { key: "my_requests", href: bridgeUrl(`/mispedidos?persona=${encodeURIComponent(userId)}`), icon: InboxOutline },
    { key: "help", href: bridgeUrl("/ayuda"), icon: BookClosedOutline },
  ] as const;

  return (
    <WidgetCard title={t("home.tn.quick.title")} onHide={onHide} handle={props.handle}>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {items.map((item) => (
          <a
            key={item.key}
            href={item.href}
            {...externalLink}
            className="tn-acceso flex items-center gap-3 rounded-lg border border-subtle bg-layer-1 p-3 hover:border-strong"
          >
            <span className="grid size-9 shrink-0 place-items-center rounded-md bg-accent-primary/10 text-accent-primary">
              <item.icon className="size-4.5" />
            </span>
            <span className="flex min-w-0 flex-col">
              <span className="text-body-sm-medium text-primary">{t(`home.tn.quick.${item.key}`)}</span>
              <span className="truncate text-caption-md-regular text-tertiary">
                {t(`home.tn.quick.${item.key}_description`)}
              </span>
            </span>
          </a>
        ))}
      </div>
    </WidgetCard>
  );
}

// lo que pidió la persona o a lo que se sumó, con su estado
export function MyRequestsWidget(props: TDataProps<"requests"> & { userId: string }) {
  const { onHide, workspaceSlug, data, userId } = props;
  const { t } = useTranslation();
  return (
    <WidgetCard
      title={t("home.tn.my_requests.title")}
      count={data.filter((request) => request.open).length}
      onHide={onHide}
      handle={props.handle}
      action={
        <a
          href={bridgeUrl(`/mispedidos?persona=${encodeURIComponent(userId)}`)}
          {...externalLink}
          className="text-caption-md-medium text-accent-primary hover:underline"
        >
          {t("home.tn.see_all")}
        </a>
      }
    >
      {data.length ? (
        <ul className="flex flex-col">
          {data.map((request) => (
            <TicketLine
              key={request.ref}
              workspaceSlug={workspaceSlug}
              ticket={request}
              detail={
                <>
                  <span className={request.open ? "text-secondary" : "text-success-primary"}>{request.status}</span>
                  {" · "}
                  {request.assignees.length
                    ? t("home.tn.my_requests.assigned_to", { names: request.assignees.join(", ") })
                    : t("home.tn.my_requests.nobody")}
                  {request.joined && ` · ${t("home.tn.my_requests.joined")}`}
                </>
              }
            />
          ))}
        </ul>
      ) : (
        <WidgetEmpty>{t("home.tn.my_requests.empty")}</WidgetEmpty>
      )}
    </WidgetCard>
  );
}

// los abiertos que nadie tomó, el que más espera arriba
export function UnassignedWidget(props: TDataProps<"unassigned">) {
  const { onHide, workspaceSlug, data } = props;
  const { t } = useTranslation();
  return (
    <WidgetCard title={t("home.tn.unassigned.title")} count={data.length} onHide={onHide} handle={props.handle}>
      {data.length ? (
        <ul className="flex flex-col">
          {data.map((ticket) => (
            <TicketLine
              key={ticket.ref}
              workspaceSlug={workspaceSlug}
              ticket={ticket}
              detail={ticket.waiting && t("home.tn.unassigned.waiting", { time: ticket.waiting })}
            />
          ))}
        </ul>
      ) : (
        <WidgetEmpty>{t("home.tn.unassigned.empty")}</WidgetEmpty>
      )}
    </WidgetCard>
  );
}

// los abiertos que ya tuvieron recordatorio por llevar mucho tiempo
export function AlertsWidget(props: TDataProps<"alerts">) {
  const { onHide, workspaceSlug, data } = props;
  const { t } = useTranslation();
  return (
    <WidgetCard title={t("home.tn.alerts.title")} count={data.length} onHide={onHide} handle={props.handle}>
      {data.length ? (
        <ul className="flex flex-col">
          {data.map((ticket) => (
            <TicketLine
              key={ticket.ref}
              workspaceSlug={workspaceSlug}
              ticket={ticket}
              detail={
                <span className="text-warning-primary">
                  {t("home.tn.alerts.reminders", { count: ticket.reminders })}
                </span>
              }
            />
          ))}
        </ul>
      ) : (
        <WidgetEmpty>{t("home.tn.alerts.empty")}</WidgetEmpty>
      )}
    </WidgetCard>
  );
}

// los totales de esta semana: tres cifras grandes y, al costado, los tiempos y la conformidad
export function WeekNumbersWidget(props: TCardProps & { data: NonNullable<TBridgeHome["numbers"]> }) {
  const { onHide, data } = props;
  const { t } = useTranslation();
  const counts = [
    ["entered", data.entered],
    ["resolved", data.resolved],
    ["still_open", data.still_open],
  ] as const;
  const details = [
    ["usual_time", data.usual_time],
    ["first_response", data.first_response],
    ["satisfied", data.satisfied],
  ] as const;
  return (
    <WidgetCard
      title={t("home.tn.numbers.title")}
      onHide={onHide}
      handle={props.handle}
      action={
        <a
          href={bridgeUrl("/numeros")}
          {...externalLink}
          className="text-caption-md-medium text-accent-primary hover:underline"
        >
          {t("home.tn.see_all")}
        </a>
      }
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
        <div className="flex flex-1 gap-8">
          {counts.map(([key, value]) => (
            <div key={key} className="flex flex-col">
              <span className="text-h3-semibold text-primary tabular-nums">{value}</span>
              <span className="text-caption-md-regular text-tertiary">{t(`home.tn.numbers.${key}`)}</span>
            </div>
          ))}
        </div>
        <dl className="flex min-w-56 flex-col gap-1.5 border-subtle sm:border-l sm:pl-6">
          {details.map(([key, value]) => (
            <div key={key} className="flex items-baseline justify-between gap-6">
              <dt className="text-caption-md-regular text-tertiary">{t(`home.tn.numbers.${key}`)}</dt>
              <dd className="text-body-sm-medium text-secondary tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </WidgetCard>
  );
}

// los últimos casos cerrados con la explicación de cómo se resolvieron
export function SolvedWidget(props: TDataProps<"solved">) {
  const { onHide, workspaceSlug, data } = props;
  const { t } = useTranslation();
  return (
    <WidgetCard
      title={t("home.tn.solved.title")}
      onHide={onHide}
      handle={props.handle}
      action={
        <a
          href={bridgeUrl("/ayuda")}
          {...externalLink}
          className="text-caption-md-medium text-accent-primary hover:underline"
        >
          {t("home.tn.see_all")}
        </a>
      }
    >
      {data.length ? (
        <ul className="grid grid-cols-1 gap-x-6 md:grid-cols-2">
          {data.map((ticket) => (
            <TicketLine
              key={ticket.ref}
              workspaceSlug={workspaceSlug}
              ticket={ticket}
              detail={<span className="line-clamp-2">{ticket.how}</span>}
            />
          ))}
        </ul>
      ) : (
        <WidgetEmpty>{t("home.tn.solved.empty")}</WidgetEmpty>
      )}
    </WidgetCard>
  );
}
