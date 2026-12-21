import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { useTheme } from "next-themes";
import { AppearanceOutline, MoonOutline } from "@makeplane/propel/icons";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";

export const NavbarTheme = observer(function NavbarTheme() {
  // states
  const [appTheme, setAppTheme] = useState("light");
  // theme
  const { setTheme, resolvedTheme } = useTheme();

  const handleTheme = () => {
    setTheme(appTheme === "light" ? "dark" : "light");
  };

  useEffect(() => {
    if (!resolvedTheme) return;
    setAppTheme(resolvedTheme);
  }, [resolvedTheme]);

  return (
    <IconButton
      size="md"
      variant="ghost"
      aria-label={appTheme === "light" ? "Switch to dark theme" : "Switch to light theme"}
      onClick={handleTheme}
      icon={<Icon icon={appTheme === "light" ? MoonOutline : AppearanceOutline} />}
    />
  );
});
