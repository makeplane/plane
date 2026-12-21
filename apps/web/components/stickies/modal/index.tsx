import { Dialog, DialogContent } from "@makeplane/propel/components/dialog";
import { useTranslation } from "@plane/i18n";
import { Stickies } from "./stickies";

type TProps = {
  isOpen: boolean;
  handleClose: () => void;
};
export function AllStickiesModal(props: TProps) {
  const { isOpen, handleClose } = props;
  const { t } = useTranslation();
  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) handleClose();
      }}
    >
      {/* the visible "Your stickies" heading lives inside `Stickies` as plain text, so name the popup here */}
      <DialogContent size="xl" height="fixed" aria-label={t("stickies.title")}>
        <Stickies handleClose={handleClose} />
      </DialogContent>
    </Dialog>
  );
}
