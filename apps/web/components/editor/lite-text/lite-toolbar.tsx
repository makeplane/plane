import type React from "react";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { AttachOutline, TopArrowOutline } from "@makeplane/propel/icons";
import type { ToolbarMenuItem } from "@plane/editor";
import { IMAGE_ITEM } from "@plane/editor";
import { useTranslation } from "@plane/i18n";

type LiteToolbarProps = {
  onSubmit: (e: React.KeyboardEvent<HTMLDivElement> | React.MouseEvent<HTMLButtonElement>) => void;
  isSubmitting: boolean;
  isEmpty: boolean;
  executeCommand: (item: ToolbarMenuItem) => void;
};

export function LiteToolbar({ onSubmit, isSubmitting, isEmpty, executeCommand }: LiteToolbarProps) {
  const { t } = useTranslation();

  return (
    <div className="flex h-6 items-center gap-1.5">
      <span className="h-4 shrink-0 border-l border-subtle-1" />
      <IconButton
        type="button"
        variant="ghost"
        size="xs"
        icon={<Icon icon={AttachOutline} />}
        aria-label={t("common.attach")}
        onClick={() => executeCommand(IMAGE_ITEM)}
      />
      <IconButton
        type="button"
        variant="primary"
        size="xs"
        icon={<Icon icon={TopArrowOutline} />}
        aria-label={t("submit")}
        onClick={(e) => onSubmit(e)}
        disabled={isEmpty || isSubmitting}
      />
    </div>
  );
}

export type { LiteToolbarProps };
