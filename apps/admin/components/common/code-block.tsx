import { cn } from "@plane/utils";

type TProps = {
  children: React.ReactNode;
  className?: string;
  darkerShade?: boolean;
};

export function CodeBlock({ children, className, darkerShade }: TProps) {
  return (
    <span
      className={cn(
        "rounded-md border border-subtle bg-surface-2 px-0.5 text-caption-sm-semibold text-tertiary",
        {
          "border-subtle bg-layer-1 text-secondary": darkerShade,
        },
        className
      )}
    >
      {children}
    </span>
  );
}
