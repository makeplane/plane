import type { ReactNode, MouseEvent as ReactMouseEvent } from "react";

/** @deprecated Use PortalWrapperProps or ModalPortalProps instead. */
export type PortalBaseConfig = {
  children: ReactNode;
  className?: string;
};

export type PortalEventHandler = () => void;
export type PortalKeyboardHandler = (event: KeyboardEvent) => void;
export type PortalMouseHandler = (event: ReactMouseEvent) => void;

/** @deprecated Use PortalWrapperProps or ModalPortalProps instead. */
export type BasePortalProps = PortalBaseConfig;
