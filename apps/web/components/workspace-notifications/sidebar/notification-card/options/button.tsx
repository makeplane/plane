import type { ReactNode } from "react";
import { IconButton } from "@makeplane/propel/components/icon-button";
// helpers
// hooks
import { usePlatformOS } from "@/hooks/use-platform-os";

type TNotificationItemOptionButton = {
  tooltipContent?: string;
  callBack: () => void;
  children: ReactNode;
};

export function NotificationItemOptionButton(props: TNotificationItemOptionButton) {
  const { tooltipContent = "", children, callBack } = props;
  // hooks
  const { isMobile } = usePlatformOS();

  return (
    <IconButton
      variant="ghost"
      size="xs"
      aria-label={tooltipContent}
      showTooltip={!isMobile}
      icon={children}
      onClick={(e) => {
        e.stopPropagation();
        e.preventDefault();
        callBack();
      }}
    />
  );
}
