import { cn } from "@plane/utils";

export type DotSeparatorProps = { className?: string };

export function DotSeparator({ className }: DotSeparatorProps) {
  return <span className={cn("size-1 shrink-0 rounded-full bg-layer-disabled", className)} aria-hidden="true" />;
}
