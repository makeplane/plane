import { PlaneToastProvider } from "@plane/blocks/toast";

/**
 * binds it to the shared toast manager. It reads the theme off the CSS variables, so there is no
 * `theme` prop. It calls `useTranslation`, so this must stay inside `TranslationProvider` (see
 * `app/providers.tsx`).
 */
export function ToastProvider({ children }: { children: React.ReactNode }) {
  return <PlaneToastProvider>{children}</PlaneToastProvider>;
}
