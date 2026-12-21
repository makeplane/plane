import { observer } from "mobx-react";
import { RightSidePaneOutline } from "@makeplane/propel/icons";
import { useAppTheme } from "@/hooks/store/use-app-theme";

export const SidebarHamburgerToggle = observer(function SidebarHamburgerToggle() {
  // store hooks
  const { toggleSidebar } = useAppTheme();

  const handleClick = (e: React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    toggleSidebar();
  };

  return (
    <button
      type="button"
      className="group grid size-7 flex-shrink-0 place-items-center rounded-sm bg-surface-2 transition-colors hover:bg-layer-1"
      onClick={handleClick}
    >
      <RightSidePaneOutline className="size-3.5 text-secondary transition-colors group-hover:text-primary" />
    </button>
  );
});
