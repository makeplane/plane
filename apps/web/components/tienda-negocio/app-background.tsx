/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import useSWR from "swr";
import { useUser } from "@/hooks/store/user";
import { setToast } from "@plane/blocks/toast";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { bridgeUrl } from "@/components/home/tienda-negocio/bridge";
import { CoverPicker, coverStyle, sendToBridge } from "./cover-picker";
import type { TCover } from "./cover-picker";

// el fondo de cada persona lo guarda tickets-bridge (bridge/backgrounds.py). solo lo ve quien lo eligió
const BACKGROUND_KEY = "TN_MY_BACKGROUND";
// con esto en <html>, styles/tienda-negocio.css deja ver el fondo a través de los paneles
const ACTIVE_ATTRIBUTE = "data-tn-fondo";
// la foto se achica en el navegador antes de subirla: alcanza para una pantalla full hd y ocupa poca memoria
const MAX_SIDE = 1920;
const PHOTO_QUALITY = 0.85;

type TBackground = TCover & { url?: string };

// la foto se pide con la sesión de plane (solo su dueño la puede bajar), por eso se baja y se muestra desde memoria
const loadBackground = async (): Promise<TBackground | null> => {
  const response = await fetch(bridgeUrl("/fondo"), { credentials: "include" });
  if (!response.ok) return null;
  const { background } = (await response.json()) as { background: TCover | null };
  if (background?.kind !== "image") return background;
  const photo = await fetch(bridgeUrl("/fondo/imagen"), { credentials: "include" });
  if (!photo.ok) return null;
  return { ...background, url: URL.createObjectURL(await photo.blob()) };
};

// se baja una sola vez: cada vez que cambia, se vuelve a pintar toda la pantalla. lo actualiza la ventana del fondo
export const useMyBackground = () => {
  const { data: currentUser } = useUser();
  return useSWR<TBackground | null>(currentUser?.id ? `${BACKGROUND_KEY}_${currentUser.id}` : null, loadBackground, {
    revalidateOnFocus: false,
    revalidateOnReconnect: false,
    revalidateIfStale: false,
    shouldRetryOnError: false,
    dedupingInterval: 60_000,
  });
};

const backgroundStyle = (background: TBackground | null | undefined) =>
  background ? coverStyle(background, () => background.url ?? "") : undefined;

/** el fondo que eligió la persona, detrás de toda la app. sin fondo no hace nada */
export const AppBackground = () => {
  const { data: background } = useMyBackground();
  const kind = background?.kind;

  // cambiar esto recalcula los colores de toda la página: solo cuando se prende o se apaga el fondo
  useEffect(() => {
    const root = document.documentElement;
    if (kind) root.setAttribute(ACTIVE_ATTRIBUTE, kind);
    else root.removeAttribute(ACTIVE_ATTRIBUTE);
    return () => root.removeAttribute(ACTIVE_ATTRIBUTE);
  }, [kind]);

  // la foto anterior ya no se usa: se libera la memoria
  useEffect(() => {
    const url = background?.url;
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [background?.url]);

  if (!background) return null;
  // capa propia y quieta: la placa de video la pinta una vez y no se vuelve a dibujar al moverse por la app
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute inset-0 [transform:translateZ(0)] [contain:strict]"
      style={backgroundStyle(background)}
    />
  );
};

/** achica la foto a lo que entra en una pantalla y la pasa a jpg, así la subida es rápida */
const shrink = async (file: File): Promise<Blob> => {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d")?.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (blob) resolve(blob);
        else reject(new Error("no se pudo achicar la foto"));
      },
      "image/jpeg",
      PHOTO_QUALITY
    );
  });
};

type Props = {
  isOpen: boolean;
  onClose: () => void;
};

/** la ventana para elegir el fondo: un color, un degradé o una foto propia */
export const BackgroundDialog = (props: Props) => {
  const { isOpen, onClose } = props;
  const { data: background, mutate } = useMyBackground();
  const [uploading, setUploading] = useState(false);

  const pick = async (cover: TCover | null) => {
    // la foto ya es la de ahora: para cambiarla se sube otra
    if (cover?.kind === "image") return;
    const problem = await sendToBridge("/fondo", cover);
    if (problem) setToast({ type: "error", title: "No se pudo cambiar el fondo", message: problem });
    void mutate();
  };

  const upload = async (file: File) => {
    setUploading(true);
    try {
      const response = await fetch(bridgeUrl("/fondo/imagen"), {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "image/jpeg" },
        body: await shrink(file),
      });
      if (!response.ok) {
        const { message } = (await response.json()) as { message?: string };
        setToast({ type: "error", title: "No se pudo subir la foto", message: message ?? "Probá con otra." });
      }
      void mutate();
    } catch {
      setToast({ type: "error", title: "No se pudo subir la foto", message: "Probá con otra foto." });
    } finally {
      setUploading(false);
    }
  };

  const ownPhoto = background?.kind === "image" && background.url;
  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="md">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>Fondo de pantalla</DialogTitle>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            <div className="flex flex-col gap-3">
              <p className="text-body-xs-regular text-tertiary">
                Elegí un color, un degradé o una foto tuya para ver detrás de todo el sistema. Solo lo ves vos.
              </p>
              <CoverPicker
                current={background ?? undefined}
                onPick={(cover) => void pick(cover)}
                images={ownPhoto ? [{ value: background.value, url: background.url ?? "", name: "Tu foto" }] : []}
                imagesTitle="Tu foto"
                imagesEmpty="Subí una foto, por ejemplo de tu familia o de un lugar que te guste."
                onUpload={(file) => void upload(file)}
                uploading={uploading}
                previewUrl={() => background?.url ?? ""}
                previewClassName="h-32"
              />
            </div>
          </DialogBody>
        </DialogMain>
        <DialogActions>
          <Button
            type="button"
            variant="secondary"
            size="md"
            stretch="auto"
            label="Quitar fondo"
            disabled={!background}
            onClick={() => void pick(null)}
          />
          <Button type="button" variant="primary" size="md" stretch="auto" label="Listo" onClick={onClose} />
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
};
