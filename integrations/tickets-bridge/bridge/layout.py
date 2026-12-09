# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""lo que comparten todas las páginas del bridge: el estilo de plane, el logo y la barra de arriba.
los archivos (estilo, logo, letra y el cohete de carga) están en la carpeta marca/ y se sirven en /marca."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

if TYPE_CHECKING:
    from .service import TicketService

FILES = Path(__file__).with_name("marca")

HEAD = (
    '<link rel="icon" href="/marca/favicon.png" />'
    '<link rel="preload" href="/marca/inter.woff2" as="font" type="font/woff2" crossorigin />'
    '<link rel="stylesheet" href="/marca/plane.css" />'
)

LOGO = (
    '<a class="tn-logo" href="/" aria-label="Tienda Negocio"><picture>'
    '<source srcset="/marca/logo-oscuro.svg" media="(prefers-color-scheme: dark)" />'
    '<img src="/marca/logo-claro.svg" alt="Tienda Negocio" width="113" height="30" /></picture></a>'
)

# el cohete que aparece mientras se manda algo. las páginas lo muestran sacándole el hidden
LOADING = (
    '<div class="tn-cargando" id="cargando" role="status" hidden><div class="tn-cohete">'
    '<img src="/marca/cohete.gif" alt="" width="96" height="96" /></div><span id="cargando-texto">Enviando…</span></div>'
)


def bar(service: TicketService, current: str) -> str:
    """la barra de arriba con el logo y las páginas que estén prendidas. ``current`` marca dónde se está."""
    pages = []
    if service.config.form is not None:
        pages += [("/", "Hacer un pedido"), ("/mispedidos", "Mis pedidos"), ("/ayuda", "Ayuda")]
    if service.config.dashboard is not None:
        pages.append(("/numeros", "Números"))
    links = "".join(
        f'<a href="{path}"{" aria-current=page" if path == current else ""}>{label}</a>' for path, label in pages
    )
    return f'<header class="tn-barra">{LOGO}<nav aria-label="Páginas">{links}</nav></header>'


def fill(page: str, service: TicketService, current: str) -> str:
    """pone el estilo, la barra y el cohete de carga en una página."""
    return page.replace("{{head}}", HEAD).replace("{{barra}}", bar(service, current)).replace("{{cargando}}", LOADING)


def mount(app: FastAPI) -> None:
    app.mount("/marca", StaticFiles(directory=FILES), name="marca")
