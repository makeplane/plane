/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useRef } from "react";
import type { CSSProperties } from "react";
import { Button } from "@makeplane/propel/components/button";
import { TickOutline, UploadOutline } from "@makeplane/propel/icons";
import { cn } from "@plane/utils";
import { bridgeUrl } from "@/components/home/tienda-negocio/bridge";

// lo que se elige para la portada de una tarjeta o el fondo del sistema. lo guarda tickets-bridge
export type TCover = { kind: "color" | "gradient" | "image"; value: string };

export const COVER_COLORS: { name: string; value: string }[] = [
  { name: "Rojo", value: "#ef4444" },
  { name: "Naranja", value: "#f97316" },
  { name: "Ámbar", value: "#f59e0b" },
  { name: "Amarillo", value: "#eab308" },
  { name: "Lima", value: "#84cc16" },
  { name: "Verde", value: "#22c55e" },
  { name: "Turquesa", value: "#14b8a6" },
  { name: "Celeste", value: "#06b6d4" },
  { name: "Azul", value: "#3b82f6" },
  { name: "Índigo", value: "#6366f1" },
  { name: "Violeta", value: "#a855f7" },
  { name: "Rosa", value: "#ec4899" },
  { name: "Gris", value: "#64748b" },
];

// el bridge guarda solo el nombre; si se borra uno de acá, las tarjetas que lo usaban quedan sin portada
export const COVER_GRADIENTS: Record<string, { name: string; css: string }> = {
  atardecer: { name: "Atardecer", css: "linear-gradient(135deg, #ff9a56, #ff6a88)" },
  oceano: { name: "Océano", css: "linear-gradient(135deg, #2193b0, #6dd5ed)" },
  bosque: { name: "Bosque", css: "linear-gradient(135deg, #11998e, #38ef7d)" },
  uva: { name: "Uva", css: "linear-gradient(135deg, #8e2de2, #4a00e0)" },
  durazno: { name: "Durazno", css: "linear-gradient(135deg, #ffecd2, #fcb69f)" },
  noche: { name: "Noche", css: "linear-gradient(135deg, #141e30, #243b55)" },
  caramelo: { name: "Caramelo", css: "linear-gradient(135deg, #f7971e, #ffd200)" },
  chicle: { name: "Chicle", css: "linear-gradient(135deg, #ee9ca7, #ffdde1)" },
  aurora: { name: "Aurora", css: "linear-gradient(135deg, #00c9ff, #92fe9d)" },
  lavanda: { name: "Lavanda", css: "linear-gradient(135deg, #c471f5, #fa71cd)" },
};

/** el estilo para pintar una portada. ``imageUrl`` pasa la dirección guardada a una que el navegador pueda abrir */
export const coverStyle = (cover: TCover | undefined, imageUrl: (value: string) => string = (v) => v) => {
  if (!cover) return undefined;
  if (cover.kind === "color") return { backgroundColor: cover.value } satisfies CSSProperties;
  if (cover.kind === "gradient") {
    const gradient = COVER_GRADIENTS[cover.value];
    return gradient ? ({ backgroundImage: gradient.css } satisfies CSSProperties) : undefined;
  }
  return {
    backgroundImage: `url("${encodeURI(imageUrl(cover.value))}")`,
    backgroundSize: "cover",
    backgroundPosition: "center",
  } satisfies CSSProperties;
};

/** manda algo al bridge con la sesión de plane, que es como sabe quién lo pide. devuelve el mensaje si falla */
export const sendToBridge = async (path: string, cover: TCover | null): Promise<string | null> => {
  try {
    const response = await fetch(bridgeUrl(path), {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cover ?? { kind: "none" }),
    });
    if (response.ok) return null;
    const data = (await response.json()) as { message?: string };
    return data.message ?? "No se pudo guardar.";
  } catch {
    return "No responde tickets-bridge.";
  }
};

const same = (a: TCover | undefined, kind: TCover["kind"], value: string) => a?.kind === kind && a.value === value;

type SwatchProps = {
  label: string;
  style: CSSProperties | undefined;
  selected: boolean;
  onClick: () => void;
  tall?: boolean;
};

const Swatch = ({ label, style, selected, onClick, tall = false }: SwatchProps) => (
  <button
    type="button"
    title={label}
    aria-label={label}
    aria-pressed={selected}
    onClick={onClick}
    style={style}
    className={cn(
      "relative grid place-items-center rounded-md border border-subtle-1 transition-transform hover:scale-105 focus-visible:outline-2 focus-visible:outline-accent-strong",
      tall ? "h-14" : "h-9",
      { "outline-2 outline-offset-2 outline-accent-strong": selected }
    )}
  >
    {selected && <TickOutline className="size-4 text-white drop-shadow" />}
  </button>
);

type Props = {
  current: TCover | undefined;
  onPick: (cover: TCover | null) => void;
  /** imágenes que ya se pueden usar: ``value`` es lo que se guarda y ``url`` lo que se muestra */
  images: { value: string; url: string; name: string }[];
  imagesTitle: string;
  imagesEmpty: string;
  onUpload?: (file: File) => void;
  uploading?: boolean;
  /** cómo se ve la elección, arriba de todo */
  previewUrl?: (value: string) => string;
  previewClassName?: string;
};

/** colores, degradés e imágenes para elegir. lo usan la portada de las tarjetas y el fondo del sistema */
export const CoverPicker = (props: Props) => {
  const { current, onPick, images, imagesTitle, imagesEmpty, onUpload, uploading, previewUrl, previewClassName } =
    props;
  const fileRef = useRef<HTMLInputElement>(null);

  return (
    <div className="flex flex-col gap-4">
      <div
        className={cn(
          "grid h-24 place-items-center rounded-lg border border-subtle-1 bg-layer-1 text-body-xs-regular text-tertiary",
          previewClassName
        )}
        style={coverStyle(current, previewUrl)}
      >
        {!current && "Sin portada"}
      </div>

      <section className="flex flex-col gap-2">
        <h6 className="text-body-xs-medium text-secondary">Colores</h6>
        <div className="grid grid-cols-7 gap-2">
          {COVER_COLORS.map((color) => (
            <Swatch
              key={color.value}
              label={color.name}
              style={{ backgroundColor: color.value }}
              selected={same(current, "color", color.value)}
              onClick={() => onPick({ kind: "color", value: color.value })}
            />
          ))}
        </div>
      </section>

      <section className="flex flex-col gap-2">
        <h6 className="text-body-xs-medium text-secondary">Degradés</h6>
        <div className="grid grid-cols-5 gap-2">
          {Object.entries(COVER_GRADIENTS).map(([key, gradient]) => (
            <Swatch
              key={key}
              label={gradient.name}
              style={{ backgroundImage: gradient.css }}
              selected={same(current, "gradient", key)}
              onClick={() => onPick({ kind: "gradient", value: key })}
            />
          ))}
        </div>
      </section>

      <section className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2">
          <h6 className="text-body-xs-medium text-secondary">{imagesTitle}</h6>
          {onUpload && (
            <>
              <input
                ref={fileRef}
                type="file"
                accept="image/png,image/jpeg,image/webp,image/gif"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (file) onUpload(file);
                }}
              />
              <Button
                type="button"
                variant="secondary"
                size="sm"
                stretch="auto"
                icon={<UploadOutline className="size-3.5" />}
                label={uploading ? "Subiendo…" : "Subir imagen"}
                loading={uploading}
                disabled={uploading}
                onClick={() => fileRef.current?.click()}
              />
            </>
          )}
        </div>
        {images.length > 0 ? (
          <div className="grid grid-cols-4 gap-2">
            {images.map((image) => (
              <Swatch
                key={image.value}
                tall
                label={image.name}
                style={coverStyle({ kind: "image", value: image.url })}
                selected={same(current, "image", image.value)}
                onClick={() => onPick({ kind: "image", value: image.value })}
              />
            ))}
          </div>
        ) : (
          <p className="text-body-xs-regular text-tertiary">{imagesEmpty}</p>
        )}
      </section>
    </div>
  );
};
