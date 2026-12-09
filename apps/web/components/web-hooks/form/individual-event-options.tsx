/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Control } from "react-hook-form";
import { Controller } from "react-hook-form";
import { CheckboxField } from "@makeplane/propel/components/checkbox-field";
import type { IWebhook } from "@plane/types";

export const INDIVIDUAL_WEBHOOK_OPTIONS: {
  key: keyof IWebhook;
  label: string;
  description: string;
}[] = [
  {
    key: "project",
    label: "Proyectos",
    description: "Proyecto creado, actualizado o eliminado",
  },
  {
    key: "cycle",
    label: "Ciclos",
    description: "Ciclo creado, actualizado o eliminado",
  },
  {
    key: "issue",
    label: "Tickets",
    description: "Ticket creado, actualizado, eliminado o agregado a un ciclo o módulo",
  },
  {
    key: "module",
    label: "Módulos",
    description: "Módulo creado, actualizado o eliminado",
  },
  {
    key: "issue_comment",
    label: "Comentarios de tickets",
    description: "Comentario publicado, actualizado o eliminado",
  },
];

type Props = {
  control: Control<IWebhook, any>;
};

export function WebhookIndividualEventOptions({ control }: Props) {
  return (
    <div className="grid grid-cols-1 gap-x-4 gap-y-8 px-6 lg:grid-cols-2">
      {INDIVIDUAL_WEBHOOK_OPTIONS.map((option) => (
        <Controller
          key={option.key}
          control={control}
          name={option.key}
          render={({ field: { onChange, value } }) => (
            <CheckboxField
              name={option.key}
              label={option.label}
              size="lg"
              description={option.description}
              stretch="full"
              checked={value === true}
              onCheckedChange={onChange}
            />
          )}
        />
      ))}
    </div>
  );
}
