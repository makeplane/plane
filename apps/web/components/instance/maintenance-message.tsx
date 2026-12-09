/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export function MaintenanceMessage() {
  const linkMap = [
    {
      key: "mail_to",
      label: "Contactar a soporte",
      value: "mailto:support@plane.so",
    },
  ];

  return (
    <>
      <div className="flex flex-col gap-2.5">
        <h1 className="text-left text-h5-semibold text-primary">
          &#x1F6A7; Parece que la app no arrancó correctamente
        </h1>
        <span className="text-left text-body-sm-medium text-secondary">
          Puede que algunos servicios no hayan podido iniciar. Revisá los registros de los contenedores para identificar
          y resolver el problema. Si no podés resolverlo, contactá a soporte para pedir ayuda.
        </span>
      </div>
      <div className="mt-1 flex items-center justify-start gap-6">
        {linkMap.map((link) => (
          <div key={link.key}>
            <a
              href={link.value}
              target="_blank"
              rel="noopener noreferrer"
              className="text-body-xs-regular text-accent-primary hover:underline"
            >
              {link.label}
            </a>
          </div>
        ))}
      </div>
    </>
  );
}
