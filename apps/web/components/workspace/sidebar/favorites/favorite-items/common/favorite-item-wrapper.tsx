import React from "react";
import { ListItem } from "@makeplane/propel/components/list";
// helpers
import { cn } from "@plane/utils";

type Props = {
  children: React.ReactNode;
  elementRef: React.RefObject<HTMLDivElement | null>;
  isMenuActive?: boolean;
};

export function FavoriteItemWrapper(props: Props) {
  const { children, elementRef, isMenuActive = false } = props;
  return (
    <ListItem
      density="comfortable"
      render={
        <div
          ref={elementRef}
          className={cn("group/project-item", {
            "bg-surface-2": isMenuActive,
          })}
        />
      }
    >
      {children}
    </ListItem>
  );
}
