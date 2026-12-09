/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// lo que se muestra en el botón de ayuda → novedades. la primera es la última actualización:
// cuando sumemos algo nuevo, se agrega arriba de todo con la fecha del día

export type TNovedad = {
  date: string; // año-mes-día
  title: string;
  items: string[];
};

export const NOVEDADES: TNovedad[] = [
  {
    date: "2026-12-09",
    title: "Tutorial, guía en PDF y tarjetas nuevas",
    items: [
      "Ayuda → Tutorial oscurece la pantalla y te muestra, paso a paso, para qué sirve cada cosa de lo que estás viendo. Se abre solo la primera vez que entrás.",
      "Ayuda → Documentación abre la guía completa en PDF: crear, ordenar, asignar y comentar tickets desde Plane, Telegram o el enlace rápido, las reglas y la IA.",
      "Las tarjetas del tablero son más limpias: blancas, con una cinta del color del equipo y una línea punteada como el talón de un ticket. Las portadas siguen igual.",
      "La web pide menos al navegador: va más rápida y usa menos memoria.",
    ],
  },
  {
    date: "2026-12-09",
    title: "Portadas en las tarjetas y fondo de pantalla",
    items: [
      "Cada tarjeta del tablero puede llevar una portada: un color, un degradé o una imagen. Se cambia desde el menú «⋯» de la tarjeta → Cambiar portada.",
      "Podés poner un fondo detrás de todo el sistema: un color, un degradé o una foto tuya, por ejemplo de tu familia. Está en tu foto de perfil (abajo a la izquierda) → Fondo de pantalla. Solo lo ves vos.",
    ],
  },
  {
    date: "2026-12-09",
    title: "Pedir solución a la IA",
    items: [
      "Arriba del cuadro de comentarios de cada ticket hay un botón «Pedir solución»: la IA lee el ticket, sus comentarios, los casos parecidos y el código, y deja una propuesta como comentario.",
      "Solo lee: no cambia nada del ticket ni del código. La propuesta hay que revisarla antes de usarla.",
    ],
  },
  {
    date: "2026-12-09",
    title: "Tiempo límite, tickets quietos y equipos desde /admin",
    items: [
      "Cada tarjeta dice cuánto le queda para resolverse según su prioridad: se pone naranja cuando queda poco y roja cuando se pasó.",
      "Las tarjetas que llevan días sin ningún cambio se ven apagadas y dicen hace cuánto que nadie las toca.",
      "Los equipos se crean y se renombran desde /admin, y su etiqueta en Plane cambia sola.",
      "Los tipos de pedido del formulario y sus preguntas también se cambian desde /admin.",
    ],
  },
  {
    date: "2026-12-09",
    title: "Más simple, todo en español y respuestas sugeridas",
    items: [
      "Toda la app está en español: estados, prioridades, fechas, menús, avisos y el editor.",
      "Menos menús: sacamos notas, borradores, analíticas, ciclos, módulos y páginas, que no usamos para los tickets.",
      "Cuando entra un ticket parecido a otros ya resueltos, la IA deja una respuesta sugerida con qué probar.",
      "Las reglas, los equipos, las guías y las respuestas rápidas se cambian desde /admin en la página de pedidos, sin tocar archivos.",
    ],
  },
  {
    date: "2026-12-07",
    title: "Inicio nuevo y la marca de Tienda Negocio",
    items: [
      "El inicio ahora tiene accesos rápidos para hacer un pedido, ver tus pedidos y entrar a la ayuda.",
      "Nuevos cuadros en el inicio: tus pedidos, los tickets que nadie tomó, los que ya tuvieron alerta, los números de la semana y cómo se resolvieron los últimos casos.",
      "Cada cuadro se puede ocultar con el ojito y volver a mostrar desde abajo.",
      "Los cuadros se acomodan como quieras: arrastralos desde la manija de la izquierda del título.",
      "El formulario, mis pedidos, la ayuda y los números ahora se ven igual que Plane, con el logo arriba y el cohete mientras se manda un pedido.",
      "Logo, íconos y animación de carga de Tienda Negocio, con transiciones más suaves en todo el sitio.",
      "Sacamos los botones de Plane que llevaban a GitHub, a planes pagos o a ventas.",
    ],
  },
  {
    date: "2026-12-07",
    title: "Cómo se resolvió, mis pedidos y ayuda",
    items: [
      "Al cerrar un ticket, el bot te pregunta cómo lo resolviste y eso se le muestra al próximo que pida algo parecido.",
      'También vale comentar en el ticket empezando con "Solución:".',
      "Mis pedidos: en la página del formulario y con /mispedidos en Telegram ves cómo van tus pedidos.",
      "Ayuda: guías y casos resueltos, con un buscador, para probar antes de pedir.",
      "En los números se suma la primera respuesta: cuánto se tarda en contestarle a quien pidió.",
      "Si algo del sistema deja de andar, le llega un aviso a quien lo administra.",
    ],
  },
  {
    date: "2026-12-07",
    title: "Varios a la vez y pedidos guiados",
    items: [
      "En el tablero podés elegir varios tickets y cambiarlos todos juntos.",
      "Antes de crear un pedido se muestran los pasos para probar primero y los pedidos parecidos que ya están abiertos.",
      "El formulario acepta archivos y capturas pegadas con Ctrl+V, y pregunta el tipo de pedido.",
      "El resumen semanal queda en su propia columna del tablero.",
    ],
  },
  {
    date: "2026-12-04",
    title: "Telegram y números",
    items: [
      "Avisos, comentarios, botones y pedidos por Telegram, a cada responsable.",
      "Fotos, tickets trabados, vacaciones, tickets que se repiten solos y la pantalla de números.",
      "El tablero, el chat y los números se actualizan solos.",
    ],
  },
];
