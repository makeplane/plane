/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { PageHead } from "@/components/core/page-title";
import { GoogleCalendarConnect } from "./google-calendar-connect";

export function IntegrationsProfileSettings() {
  return (
    <>
      <PageHead title="Profile - Integrations" />
      <div className="flex flex-col gap-6">
        <div>
          <h3 className="text-h5-medium">Integrations</h3>
          <p className="text-sm text-custom-text-300 mt-1">Connect third-party services to your Plane account.</p>
        </div>
        <GoogleCalendarConnect />
      </div>
    </>
  );
}
