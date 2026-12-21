import * as React from "react";

export type PlaneLogoProps = React.ComponentPropsWithoutRef<"svg">;

export function PlaneLogo({ width = "52", height = "52", className, color = "currentColor" }: PlaneLogoProps) {
  return (
    <svg
      width={width}
      height={height}
      viewBox="167.1 265.6 334 334"
      fill={color}
      xmlns="http://www.w3.org/2000/svg"
      className={className}
    >
      <path
        d="M209 315.8 H452.5 C458.6 315.8 463.5 320.7 463.5 326.8 V366.6 C463.5 372.7 458.6 377.6 452.5 377.6 H335.5 V487 L409.8 412.1 C411.5 410.4 413.6 409.5 416 409.5 H465.4 C470.4 409.5 472.6 415.2 469 418.9 L348 541.4 C342.9 546.6 336.2 549.5 329 549.5 H293 C281.7 549.5 272.5 540.3 272.5 529 V377.6 H209 C202.9 377.6 198 372.7 198 366.6 V326.8 C198 320.7 202.9 315.8 209 315.8 Z"
        fill={color}
      />
    </svg>
  );
}
