/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { isRouteErrorResponse } from "react-router";
import { Banner } from "@makeplane/propel/components/banner";
import { InfoFilled } from "@makeplane/propel/icons";
import { Button } from "@makeplane/propel/components/button";
import { Card } from "@plane/blocks/card";

interface ErrorActionsProps {
  onGoHome: () => void;
  onReload?: () => void;
}

function ErrorActions({ onGoHome, onReload }: ErrorActionsProps) {
  return (
    <div className="flex gap-3 pt-2">
      <Button variant="primary" size="md" stretch="auto" label="Ir al inicio" onClick={onGoHome} />
      {onReload && (
        <Button variant="secondary" size="md" stretch="auto" label="Recargar la página" onClick={onReload} />
      )}
    </div>
  );
}

interface DevErrorComponentProps {
  error: unknown;
  onGoHome: () => void;
  onReload: () => void;
}

export function DevErrorComponent({ error, onGoHome, onReload }: DevErrorComponentProps) {
  if (isRouteErrorResponse(error)) {
    return (
      <div className="flex min-h-screen items-start justify-center bg-surface-2 p-6 transition-none">
        <div className="mt-12 w-full max-w-4xl space-y-4 transition-none">
          <Banner placement="page" variant="danger" icon={<InfoFilled />} title="Respuesta de error de ruta" />

          <Card variant="with-shadow" className="!p-6 transition-none">
            <div className="space-y-4">
              <div>
                <h2 className="mb-2 text-h4-semibold text-danger-primary">
                  {error.status} {error.statusText}
                </h2>
                <div className="bg-subtle-1 h-px w-full" />
              </div>

              <div className="space-y-2">
                <h3 className="text-body-xs-medium tracking-wide text-tertiary uppercase">Datos del error</h3>
                <div className="rounded-md bg-layer-1 p-4">
                  <p className="font-code text-body-xs-regular text-secondary">{error.data}</p>
                </div>
              </div>

              <ErrorActions onGoHome={onGoHome} onReload={onReload} />
            </div>
          </Card>
        </div>
      </div>
    );
  }

  if (error instanceof Error) {
    return (
      <div className="flex min-h-screen items-start justify-center bg-surface-2 p-6 transition-none">
        <div className="mt-12 w-full max-w-4xl space-y-4 transition-none">
          <Banner placement="page" variant="danger" icon={<InfoFilled />} title="Error de ejecución" />
          <Card variant="with-shadow" className="!p-6 transition-none">
            <div className="space-y-4">
              <div>
                <h2 className="mb-2 text-h4-semibold text-danger-primary">Error</h2>
                <div className="bg-subtle-1 h-px w-full" />
              </div>

              <div className="space-y-2">
                <h3 className="text-body-xs-medium tracking-wide text-tertiary uppercase">Mensaje</h3>
                <div className="rounded-md bg-layer-1 p-4">
                  <p className="text-body-xs-medium text-primary">{error.message}</p>
                </div>
              </div>

              {error.stack && (
                <div className="space-y-2">
                  <h3 className="text-body-xs-medium tracking-wide text-tertiary uppercase">Seguimiento de la pila</h3>
                  <div className="max-h-96 overflow-auto rounded-md border border-subtle bg-layer-1">
                    <pre className="p-4 font-code text-caption-sm-regular break-words whitespace-pre-wrap text-secondary">
                      {error.stack}
                    </pre>
                  </div>
                </div>
              )}

              <ErrorActions onGoHome={onGoHome} onReload={onReload} />
            </div>
          </Card>

          <Card variant="without-shadow" className="bg-layer-1 !p-4 transition-none">
            <div className="flex items-start gap-3">
              <InfoFilled className="mt-0.5 size-5 flex-shrink-0 text-tertiary" />
              <div className="space-y-1">
                <p className="text-body-xs-medium text-secondary">Modo desarrollo</p>
                <p className="text-caption-sm-regular text-tertiary">
                  Esta vista detallada del error solo se ve en desarrollo. En producción, los usuarios van a ver una
                  página de error más amigable.
                </p>
              </div>
            </div>
          </Card>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-start justify-center bg-surface-2 p-6 transition-none">
      <div className="mt-12 w-full max-w-4xl space-y-4 transition-none">
        <Banner placement="page" variant="danger" icon={<InfoFilled />} title="Error desconocido" />

        <Card variant="with-shadow" className="!p-6">
          <div className="space-y-4">
            <div>
              <h2 className="mb-2 text-h4-semibold text-primary">Error desconocido</h2>
              <div className="bg-subtle-1 h-px w-full" />
            </div>

            <div className="rounded-md bg-layer-1 p-4">
              <p className="text-body-xs-regular text-secondary">
                Ocurrió un error desconocido. Probá recargar la página o contactá a soporte si el problema continúa.
              </p>
            </div>

            <ErrorActions onGoHome={onGoHome} onReload={onReload} />
          </div>
        </Card>
      </div>
    </div>
  );
}
