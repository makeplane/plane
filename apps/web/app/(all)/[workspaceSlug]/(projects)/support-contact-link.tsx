import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";

const HELP_NUMBER = "+255778769590";
const DEVELOPER_EMAIL = "coderxsultan@gmail.com";
const DEVELOPER_PORTFOLIO = "https://mohamadkamardin.space";

export function SupportContactLink() {
  const { t } = useTranslation();
  const label = t("home.support_contact");

  return (
    <Menu>
      <MenuTrigger
        render={
          <Button
            variant="tertiary"
            size="md"
            stretch="auto"
            nativeButton
            aria-label={label}
            label={label}
          />
        }
      />
      <MenuContent side="bottom" align="end">
        <MenuItem
          label={t("home.help_number")}
          onClick={() => {
            window.location.href = `tel:${HELP_NUMBER}`;
          }}
        />
        <MenuItem
          label={t("home.developer_email")}
          onClick={() => {
            window.location.href = `mailto:${DEVELOPER_EMAIL}`;
          }}
        />
        <MenuItem
          label={t("home.developer_portfolio")}
          onClick={() => {
            window.open(DEVELOPER_PORTFOLIO, "_blank", "noopener,noreferrer");
          }}
        />
      </MenuContent>
    </Menu>
  );
}
