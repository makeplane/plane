import { DownloadOutline } from "@makeplane/propel/icons";
import { Icon } from "@makeplane/propel/components/icon";
import { ToolbarButton } from "@makeplane/propel/elements/toolbar";
import { Tooltip } from "@makeplane/propel/components/tooltip";
// local imports
import { openImageInNewTab } from "../../utils";

type Props = {
  src: string;
};

export function ImageDownloadAction(props: Props) {
  const { src } = props;

  return (
    <Tooltip label="Download">
      <ToolbarButton
        type="button"
        size="sm"
        labeled={false}
        onClick={() => openImageInNewTab(src)}
        aria-label="Download image"
      >
        <Icon icon={DownloadOutline} />
      </ToolbarButton>
    </Tooltip>
  );
}
