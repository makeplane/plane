import { useTheme } from "next-themes";
// assets
import TaskikaLogoLight from "@/app/assets/taskika/Taskika-Logo-Primary.svg?url";
import TaskikaLogoDark from "@/app/assets/taskika/Taskika-Logo-White.svg?url";

export function LogoSpinner() {
  const { resolvedTheme } = useTheme();

  const logoSrc = resolvedTheme === "dark" ? TaskikaLogoDark : TaskikaLogoLight;

  return (
    <div className="flex items-center justify-center">
      <img src={logoSrc} alt="logo" className="h-6 w-auto animate-pulse object-contain sm:h-11" />
    </div>
  );
}
