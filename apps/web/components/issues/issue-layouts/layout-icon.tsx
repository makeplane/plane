import { BoardOutline, CalendarOutline, ListOutline, TableOutline, TimelineOutline } from "@makeplane/propel/icons";
import type { ISvgIcons } from "@plane/blocks/icons";
import { EIssueLayoutTypes } from "@plane/types";

export function IssueLayoutIcon({
  layout,
  size,
  ...props
}: { layout: EIssueLayoutTypes; size?: number } & Omit<ISvgIcons, "width" | "height">) {
  const iconProps = {
    ...props,
    ...(size && { width: size, height: size }),
  };

  switch (layout) {
    case EIssueLayoutTypes.LIST:
      return <ListOutline {...iconProps} />;
    case EIssueLayoutTypes.KANBAN:
      return <BoardOutline {...iconProps} />;
    case EIssueLayoutTypes.CALENDAR:
      return <CalendarOutline {...iconProps} />;
    case EIssueLayoutTypes.SPREADSHEET:
      return <TableOutline {...iconProps} />;
    case EIssueLayoutTypes.GANTT:
      return <TimelineOutline {...iconProps} />;
    default:
      return null;
  }
}
