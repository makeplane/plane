import Link from "next/link";
import { useTheme } from "next-themes";
import { cn } from "@plane/utils";
// assets
import TaskikaLogoLight from "@/app/assets/taskika/Taskika-Logo-Primary.svg?url";
import TaskikaLogoWhite from "@/app/assets/taskika/Taskika-Logo-White.svg?url";
// local
import { BACK_TO_SIGN_IN_LABEL, BRAND_NAME, LEGAL_DOCUMENTS, type LegalDocument } from "./legal-content";

type LegalPageProps = {
  document: LegalDocument;
};

export function LegalPage({ document }: LegalPageProps) {
  const { resolvedTheme } = useTheme();
  const logoSrc = resolvedTheme === "dark" ? TaskikaLogoWhite : TaskikaLogoLight;
  const currentYear = new Date().getFullYear();

  return (
    <div className="h-full w-full overflow-y-auto bg-surface-1">
      <header className="sticky top-0 z-10 border-b border-subtle bg-surface-1/95 backdrop-blur-sm">
        <div className="mx-auto flex h-16 w-full max-w-4xl items-center justify-between gap-4 px-5 sm:px-8">
          <Link href="/" className="flex shrink-0 items-center">
            <img src={logoSrc} alt={BRAND_NAME} className="h-5 w-auto" />
          </Link>
          <nav className="flex items-center gap-1 sm:gap-2">
            {LEGAL_DOCUMENTS.map((item) => (
              <Link
                key={item.slug}
                href={`/${item.slug}/`}
                aria-current={item.slug === document.slug ? "page" : undefined}
                className={cn(
                  "rounded-md px-2.5 py-1.5 text-body-xs-medium transition-colors sm:text-body-sm-medium",
                  item.slug === document.slug
                    ? "bg-layer-1 text-primary"
                    : "text-tertiary hover:bg-layer-1 hover:text-primary"
                )}
              >
                {item.name}
              </Link>
            ))}
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-4xl px-5 py-10 sm:px-8 sm:py-14">
        <div className="max-w-3xl">
          <p className="text-body-xs-semibold tracking-wide text-accent-primary uppercase">{document.name}</p>
          <h1 className="mt-2 text-h2-semibold text-primary">{document.name}</h1>
          <p className="mt-2 text-body-xs-medium text-tertiary">{document.updated}</p>
          <p className="mt-6 text-body-md-regular text-secondary">{document.summary}</p>

          <div className="mt-10 flex flex-col gap-8">
            {document.sections.map((section) => (
              <section key={section.id} className="flex flex-col gap-3">
                <h2 className="text-h5-semibold text-primary">{section.name}</h2>
                {section.body.map((paragraph) => (
                  <p key={paragraph} className="text-body-sm-regular text-secondary">
                    {paragraph}
                  </p>
                ))}
                {section.list && (
                  <ul className="flex list-disc flex-col gap-2 pl-5 text-body-sm-regular text-secondary">
                    {section.list.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                )}
              </section>
            ))}
          </div>

          <div className="mt-12 flex flex-wrap items-center justify-between gap-4 border-t border-subtle pt-6">
            <Link href="/" className="text-body-sm-medium text-accent-primary underline-offset-4 hover:underline">
              {BACK_TO_SIGN_IN_LABEL}
            </Link>
            <p className="text-body-xs-regular text-tertiary">
              {"\u00A9"} {currentYear} {BRAND_NAME}
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}
