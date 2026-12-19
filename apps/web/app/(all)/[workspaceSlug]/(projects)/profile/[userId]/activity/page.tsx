/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// components
import { PageHead } from "@/components/core/page-title";
import { ProfileActivityView } from "@/components/profile/activity/view";

export default function ProfileActivityPage() {
  return (
    <>
      <PageHead title="Profile - Activity" />
      <ProfileActivityView />
    </>
  );
}
