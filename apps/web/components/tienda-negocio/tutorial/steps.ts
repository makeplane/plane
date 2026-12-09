/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// los pasos del tutorial, por pantalla. cada paso ilumina lo que marca ``target`` (un selector, casi siempre un
// data-tour puesto en el componente). si no lo encuentra, el paso se muestra en el medio o, si es ``optional``, se saltea

export type TTutorialStep = {
  target?: string;
  title: string;
  body: string;
  optional?: boolean;
};

export type TChapterKey = "inicio" | "tablero" | "ticket" | "tu-trabajo" | "general";

/** cómo se llega al capítulo que sigue: ir a una página o abrir la primera tarjeta del tablero */
export type TNextAction = "ir-al-tablero" | "abrir-tarjeta" | "ir-a-tu-trabajo";

export type TChapter = {
  title: string;
  steps: TTutorialStep[];
  next?: { chapter: TChapterKey; label: string; action: TNextAction };
};

// la primera tarjeta, en el tablero o en la lista
export const CARD_SELECTOR = '[data-tour="tarjeta"], a[id^="issue-"]';

export const CHAPTERS: Record<TChapterKey, TChapter> = {
  inicio: {
    title: "Inicio",
    steps: [
      {
        title: "¡Hola! Te muestro cómo se usa",
        body: "Son un par de minutos. Podés cerrarlo cuando quieras con Esc y repetirlo desde Ayuda → Tutorial. Con las flechas del teclado también avanzás.",
      },
      {
        target: '[data-tour="barra-lateral"]',
        title: "Todo está acá a la izquierda",
        body: "Inicio, Tu trabajo (lo tuyo) y el proyecto Tickets, donde viven todos los pedidos.",
      },
      {
        target: '[data-tour="mis-tickets"]',
        title: "Tus tickets",
        body: "Lo que tenés asignado, lo que creaste y lo que seguís. «Hacer un pedido» abre el enlace rápido, para pedir algo sin vueltas.",
        optional: true,
      },
      {
        target: '[data-tour="inicio-cuadros"]',
        title: "Los cuadros del Inicio",
        body: "Accesos rápidos, tus pedidos, lo que está sin asignar o con alerta y los números de la semana. Arrastralos para ordenarlos u ocultá los que no uses.",
        optional: true,
      },
      {
        target: '[data-tour="ayuda"]',
        title: "Ayuda",
        body: "Acá está este tutorial, la documentación completa en PDF, los atajos de teclado y las novedades.",
        optional: true,
      },
      {
        target: '[data-tour="perfil"]',
        title: "Tu foto",
        body: "Tu perfil, el tema claro u oscuro y el fondo de pantalla: un color o una foto tuya detrás de todo.",
        optional: true,
      },
    ],
    next: { chapter: "tablero", label: "Seguir: los tickets", action: "ir-al-tablero" },
  },
  tablero: {
    title: "Tickets",
    steps: [
      {
        title: "Los tickets",
        body: "Cada pedido es un ticket. Apenas entra, el sistema le pone equipo, tipo, prioridad, tiempo y dificultad, y se lo da a quien mejor sabe y menos tiene.",
      },
      {
        target: '[data-tour="vistas"]',
        title: "Cambiá cómo se ve",
        body: "Lista, Tablero, Calendario, Tabla o Línea de tiempo. Es la misma información, mostrada de otra forma.",
        optional: true,
      },
      {
        target: '[data-tour="filtros"]',
        title: "Filtrar y ordenar",
        body: "El embudo filtra (por ejemplo, la etiqueta de tu equipo). En «Mostrar» elegís el orden y cómo agrupar. Los urgentes van arriba solos.",
        optional: true,
      },
      {
        target: '[data-tour="nuevo-ticket"]',
        title: "Crear un ticket",
        body: "Con este botón o con la tecla C. Escribí qué pasa como se lo contarías a alguien; el resto se completa solo.",
        optional: true,
      },
      {
        target: CARD_SELECTOR,
        title: "Cada tarjeta",
        body: "El color es el del equipo y abajo dice cuánto le queda (naranja: poco; rojo: se pasó). Arrastrala a otra columna para cambiarle el estado. En «⋯» le cambiás la portada.",
        optional: true,
      },
    ],
    next: { chapter: "ticket", label: "Seguir: un ticket por dentro", action: "abrir-tarjeta" },
  },
  ticket: {
    title: "Un ticket",
    steps: [
      {
        target: '[data-tour="ticket-datos"]',
        title: "Los datos del ticket",
        body: "Estado, responsables, prioridad y etiquetas. Para pasárselo a otra persona, cambiá el responsable: le llega el aviso.",
        optional: true,
      },
      {
        target: '[data-tour="comentar"]',
        title: "Comentar",
        body: "Escribí acá. Con @ nombrás a alguien. Pegá capturas con Ctrl+V o arrastrá archivos (hasta 5 MB). Las respuestas rápidas traen textos ya armados.",
        optional: true,
      },
      {
        target: '[data-tour="pedir-solucion"]',
        title: "Pedirle a la IA",
        body: "La IA lee el ticket, los casos parecidos y el código, y en un par de minutos deja una propuesta como comentario.",
        optional: true,
      },
      {
        title: "Cuando lo resolvés",
        body: "Contá cómo en un comentario que empiece con «Solución:». Así le aparece a quien tenga un problema parecido.",
      },
    ],
    next: { chapter: "tu-trabajo", label: "Seguir: tu trabajo", action: "ir-a-tu-trabajo" },
  },
  "tu-trabajo": {
    title: "Tu trabajo",
    steps: [
      {
        target: '[data-tour="tu-trabajo"]',
        title: "Todo lo tuyo",
        body: "Lo que tenés asignado, lo que creaste y lo que seguís, cada cosa en su pestaña.",
        optional: true,
      },
      {
        title: "¡Listo!",
        body: "Desde Telegram también podés tomar, terminar, comentar y crear tickets. Todo está en Ayuda → Documentación. Y si te olvidás de algo, Ayuda → Tutorial.",
      },
    ],
  },
  general: {
    title: "Recorrido",
    steps: [
      {
        target: '[data-tour="barra-lateral"]',
        title: "Todo está acá a la izquierda",
        body: "Inicio, Tu trabajo y el proyecto Tickets. Desde el Inicio el tutorial te lleva por todo el sistema.",
        optional: true,
      },
      {
        target: '[data-tour="ayuda"]',
        title: "Ayuda",
        body: "Este tutorial, la documentación en PDF, los atajos de teclado y las novedades.",
        optional: true,
      },
      {
        target: '[data-tour="perfil"]',
        title: "Tu foto",
        body: "Tu perfil, el tema y el fondo de pantalla.",
        optional: true,
      },
    ],
    next: { chapter: "tablero", label: "Seguir: los tickets", action: "ir-al-tablero" },
  },
};

/** qué capítulo corresponde a la página que se está viendo */
export const chapterForPath = (pathname: string, workspaceSlug: string): TChapterKey => {
  const rest = pathname.replace(`/${workspaceSlug}`, "").replace(/\/+$/, "");
  if (rest === "" || rest === "/home") return "inicio";
  if (rest.startsWith("/browse/")) return "ticket";
  if (/^\/projects\/[^/]+\/(issues|views|cycles|modules)/.test(rest)) {
    // con un ticket abierto al costado, se explica el ticket
    return document.querySelector('[data-tour="ticket-datos"]') ? "ticket" : "tablero";
  }
  if (rest.startsWith("/profile/")) return "tu-trabajo";
  return "general";
};
