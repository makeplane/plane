/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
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
import { cn, getFileURL } from "@plane/utils";
import { bridgeUrl } from "@/components/home/tienda-negocio/bridge";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { CoverPicker, coverStyle, sendToBridge } from "./cover-picker";
import type { TCover } from "./cover-picker";

// las portadas las guarda tickets-bridge (bridge/covers.py), porque plane no tiene portadas en los tickets
const COVERS_KEY = "TN_CARD_COVERS";
const REFRESH_MS = 60_000;
const IMAGE_NAME = /\.(png|jpe?g|gif|webp|avif)$/i;

const imageUrl = (value: string) => getFileURL(value) ?? value;

// una sola consulta para todas las tarjetas: swr la comparte. si el bridge no anda, las tarjetas quedan como siempre
const useCovers = () =>
  useSWR<Record<string, TCover>>(
    COVERS_KEY,
    async () => {
      const response = await fetch(bridgeUrl("/portadas"));
      if (!response.ok) throw new Error(`tickets-bridge respondió ${response.status}`);
      return ((await response.json()) as { covers: Record<string, TCover> }).covers;
    },
    { refreshInterval: REFRESH_MS, revalidateOnFocus: true, shouldRetryOnError: false }
  );

/** la portada arriba de la tarjeta, de borde a borde. sin portada no ocupa lugar */
export const CardCover = ({ issueId }: { issueId: string }) => {
  const { data } = useCovers();
  const cover = data?.[issueId];
  if (!cover) return null;
  return (
    <div
      aria-hidden
      className={cn("-mx-3 -mt-3 rounded-t-[7px] border-b border-subtle-1", cover.kind === "image" ? "h-28" : "h-10")}
      style={coverStyle(cover, imageUrl)}
    />
  );
};

const CardCoverMenuContext = createContext<(() => void) | undefined>(undefined);

/** si la tarjeta deja cambiar su portada, su menú (el de "⋯" y el del clic derecho) muestra la opción */
export const useCardCoverMenu = () => useContext(CardCoverMenuContext);

type Props = {
  children: React.ReactNode;
  workspaceSlug: string;
  projectId: string | null | undefined;
  issueId: string;
  canEdit: boolean;
};

export const CardCoverMenuProvider = observer(function CardCoverMenuProvider(props: Props) {
  const { children, workspaceSlug, projectId, issueId, canEdit } = props;
  const [isOpen, setIsOpen] = useState(false);
  const open = useMemo(() => (canEdit && projectId ? () => setIsOpen(true) : undefined), [canEdit, projectId]);

  return (
    <CardCoverMenuContext.Provider value={open}>
      {children}
      {isOpen && projectId && (
        <CardCoverDialog
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          issueId={issueId}
          onClose={() => setIsOpen(false)}
        />
      )}
    </CardCoverMenuContext.Provider>
  );
});

type DialogProps = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  onClose: () => void;
};

const CardCoverDialog = observer(function CardCoverDialog(props: DialogProps) {
  const { workspaceSlug, projectId, issueId, onClose } = props;
  const { data, mutate } = useCovers();
  const {
    fetchAttachments,
    createAttachment,
    attachment: { getAttachmentsByIssueId, getAttachmentById },
  } = useIssueDetail();
  const [uploading, setUploading] = useState(false);
  const current = data?.[issueId];

  useEffect(() => {
    void fetchAttachments(workspaceSlug, projectId, issueId).catch(() => undefined);
  }, [fetchAttachments, workspaceSlug, projectId, issueId]);

  const images = (getAttachmentsByIssueId(issueId) ?? [])
    .map((id) => getAttachmentById(id))
    .filter((attachment) => attachment && IMAGE_NAME.test(attachment.attributes.name))
    .map((attachment) => ({
      value: attachment!.asset_url,
      url: imageUrl(attachment!.asset_url),
      name: attachment!.attributes.name,
    }));

  const pick = async (cover: TCover | null) => {
    const before = data;
    // se ve enseguida; si el bridge no la acepta, vuelve a como estaba
    void mutate(
      (covers) => {
        const next = { ...covers };
        if (cover) next[issueId] = cover;
        else delete next[issueId];
        return next;
      },
      { revalidate: false }
    );
    const problem = await sendToBridge(`/portadas/${issueId}`, cover);
    if (problem) {
      void mutate(before, { revalidate: false });
      setToast({ type: "error", title: "No se pudo cambiar la portada", message: problem });
    }
  };

  const upload = async (file: File) => {
    setUploading(true);
    try {
      // queda como adjunto del ticket, así se ve también en el detalle
      const attachment = await createAttachment(workspaceSlug, projectId, issueId, file);
      if (attachment?.asset_url) await pick({ kind: "image", value: attachment.asset_url });
    } catch {
      setToast({ type: "error", title: "No se pudo subir la imagen", message: "Probá con otra o más liviana." });
    } finally {
      setUploading(false);
    }
  };

  return (
    // la ventana está dentro de la tarjeta, que es un link: sin esto, cada clic abriría el ticket
    // oxlint-disable-next-line jsx_a11y/click-events-have-key-events oxlint-disable-next-line jsx_a11y/no-static-element-interactions
    <span onClick={(e) => e.stopPropagation()}>
      <Dialog
        open
        onOpenChange={(isOpen) => {
          if (!isOpen) onClose();
        }}
      >
        <DialogContent size="md">
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>Portada de la tarjeta</DialogTitle>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <CoverPicker
                current={current}
                onPick={(cover) => void pick(cover)}
                images={images}
                imagesTitle="Imágenes del ticket"
                imagesEmpty="Este ticket no tiene imágenes adjuntas. Subí una y queda como portada."
                onUpload={(file) => void upload(file)}
                uploading={uploading}
                previewUrl={imageUrl}
              />
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <Button
              type="button"
              variant="secondary"
              size="md"
              stretch="auto"
              label="Quitar portada"
              disabled={!current}
              onClick={() => void pick(null)}
            />
            <Button type="button" variant="primary" size="md" stretch="auto" label="Listo" onClick={onClose} />
          </DialogActions>
        </DialogContent>
      </Dialog>
    </span>
  );
});
