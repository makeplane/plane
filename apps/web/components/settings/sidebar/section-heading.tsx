import type { ReactNode } from "react";
import { ListSectionHeading } from "@makeplane/propel/components/list";

/** Static category label above a group of settings sidebar rows. */
export function SettingsSidebarSectionHeading({ children }: { children: ReactNode }) {
  return <ListSectionHeading render={<div className="!h-8" />}>{children}</ListSectionHeading>;
}
