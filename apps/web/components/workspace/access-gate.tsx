/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { useLocation } from "react-router";
// components
import { AccessLockedView } from "@/components/workspace/access-locked-view";
// hooks
import { useWorkspaceAccess } from "@/hooks/use-workspace-access";

// The billing page stays reachable while locked, so an admin can choose a plan.
const BILLING_PATH = /\/settings\/billing\/?$/;

type TAccessGateProps = {
  workspaceSlug: string;
  children: ReactNode;
};

/** Replaces the workspace's pages with the lockout view while it is locked. Billing stays open. */
export function AccessGate(props: TAccessGateProps) {
  const { workspaceSlug, children } = props;
  const { pathname } = useLocation();
  const { data, isLocked } = useWorkspaceAccess(workspaceSlug);

  if (!isLocked || BILLING_PATH.test(pathname)) {
    return <>{children}</>;
  }

  return (
    <AccessLockedView
      workspaceSlug={workspaceSlug}
      isAdmin={data?.is_admin ?? false}
      trialEndsAt={data?.trial_ends_at ?? null}
    />
  );
}
