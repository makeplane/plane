import type { ReactNode } from "react";
import { cn } from "@plane/utils";

type GovButtonProps = {
  children?: ReactNode;
  label?: ReactNode;
  onClick?: () => void;
  variant?: "primary" | "secondary" | string;
  size?: "xs" | "sm" | "md" | "lg" | string;
  type?: "button" | "submit" | "reset";
  className?: string;
  disabled?: boolean;
};

export function GovButton({ children, label, onClick, variant = "primary", size = "sm", type = "button", className, disabled }: GovButtonProps) {
  const sizeClass = size === "xs" ? "px-2 py-1 text-body-xs-medium" : "px-3 py-1.5 text-body-sm-medium";
  const variantClass =
    variant === "secondary"
      ? "border border-subtle bg-surface-1 text-secondary hover:bg-layer-1-hover"
      : "border border-accent-primary bg-accent-primary text-white hover:opacity-90";
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className={cn("rounded-md transition-opacity disabled:opacity-50", sizeClass, variantClass, className)}
    >
      {children ?? label}
    </button>
  );
}
