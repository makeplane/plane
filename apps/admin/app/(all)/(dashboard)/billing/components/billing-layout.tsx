/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { Link, useLocation } from "react-router";
// plane imports
import { cn } from "@plane/utils";
import { PageWrapper } from "@/components/common/page-wrapper";
import { useAdminLanguage } from "@/hooks/use-admin-language";
import { isPlansAccessPath, tabsFor } from "@/lib/admin-nav";

/** Billing routes are registered with a trailing slash, so compare both sides without one. */
const normalizePath = (path: string) => path.replace(/\/+$/, "") || "/";

/**
 * Secondary navigation shared by the billing pages and the plans and access pages; the address says
 * which tabs to show. The parent dashboard layout already renders the instance sidebar.
 */
function BillingNav() {
  const { pathname } = useLocation();
  const { t } = useAdminLanguage();
  const currentPath = normalizePath(pathname);

  return (
    <nav
      aria-label={t(isPlansAccessPath(pathname) ? "menu.plans_access" : "billing.nav.aria")}
      className="flex flex-wrap items-center gap-1 border-b border-subtle pb-3"
    >
      {tabsFor(pathname).map((tab) => {
        // a detail route lives under its list route, so that tab stays current
        const tabPath = normalizePath(tab.href);
        const isActive = currentPath === tabPath || currentPath.startsWith(`${tabPath}/`);

        return (
          <Link
            key={tab.href}
            to={tab.href}
            aria-current={isActive ? "page" : undefined}
            className={cn("rounded-custom px-3 py-1.5 text-body-sm-regular transition-colors", {
              "bg-accent-subtle text-accent-primary": isActive,
              "text-secondary hover:bg-layer-2 hover:text-primary": !isActive,
            })}
          >
            {t(tab.labelKey)}
          </Link>
        );
      })}
    </nav>
  );
}

type TBillingRTLFrameProps = {
  actions?: ReactNode;
  children: ReactNode;
  description: string;
  title: string;
};

/**
 * Renders a billing page through the shared admin page wrapper so width, spacing, header box and
 * scroll area match the rest of the panel. The section tabs take the first row and the title of
 * the open tab the second. The direction follows the admin language: right to
 * left for Persian, left to right for English. The shared wrapper never changes direction itself.
 */
export function BillingRTLFrame({ actions, children, description, title }: TBillingRTLFrameProps) {
  const { dir, language } = useAdminLanguage();
  const { pathname } = useLocation();
  const topNav = tabsFor(pathname).length > 0 ? <BillingNav /> : undefined;
  return (
    <div dir={dir} lang={language} className="h-full w-full">
      <PageWrapper topNav={topNav} header={{ title, description, actions }}>
        <div className="flex flex-col gap-6">{children}</div>
      </PageWrapper>
    </div>
  );
}

export function BillingSection({ children, title }: { children: ReactNode; title: string }) {
  return (
    <section className="rounded-custom flex flex-col gap-3 border border-subtle p-4">
      <h2 className="text-body-sm-semibold text-primary">{title}</h2>
      {children}
    </section>
  );
}

export function BillingEmptyState({ message }: { message: string }) {
  return (
    <div className="rounded-custom flex items-center justify-center border border-dashed border-subtle px-4 py-10 text-13 text-tertiary">
      {message}
    </div>
  );
}
