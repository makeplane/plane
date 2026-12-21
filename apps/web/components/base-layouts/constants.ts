import { BoardOutline, ListOutline, TimelineOutline } from "@makeplane/propel/icons";
import type { IBaseLayoutConfig } from "@plane/types";

export const BASE_LAYOUTS: IBaseLayoutConfig[] = [
  {
    key: "list",
    icon: ListOutline,
    label: "List Layout",
  },
  {
    key: "kanban",
    icon: BoardOutline,
    label: "Board Layout",
  },
  {
    key: "gantt",
    icon: TimelineOutline,
    label: "Gantt Layout",
  },
];
