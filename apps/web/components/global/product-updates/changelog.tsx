/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// las novedades del sistema de tickets, escritas por nosotros (ver novedades.ts).
// reemplaza a la página de cambios de plane, que no carga en esta instalación
import { NOVEDADES } from "./novedades";

const formatDate = (date: string) => {
  const [year, month, day] = date.split("-");
  return `${day}/${month}/${year}`;
};

export function ProductUpdatesChangelog() {
  return (
    <div className="flex flex-col gap-6 px-6 pb-6">
      {NOVEDADES.map((novedad, index) => (
        <article
          key={`${novedad.date}-${novedad.title}`}
          className={
            index === 0
              ? "rounded-lg border border-accent-strong/30 bg-accent-primary/5 p-4"
              : "border-t border-subtle pt-5"
          }
        >
          <p className="text-caption-md-medium text-tertiary">{formatDate(novedad.date)}</p>
          <h3 className="mt-1 text-body-md-semibold text-primary">{novedad.title}</h3>
          <ul className="mt-3 flex list-disc flex-col gap-1.5 pl-5 text-body-sm-regular text-secondary">
            {novedad.items.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </article>
      ))}
    </div>
  );
}
