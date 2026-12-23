/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Outlet } from "react-router";
import { PageHead } from "@/components/core/page-title";

// open to visitors: no authentication wrapper here
export default function PricingLayout() {
  return (
    <div className="size-full overflow-auto bg-canvas" dir="rtl">
      <PageHead title="پلن‌ها و قیمت‌ها - Projia" />
      <Outlet />
    </div>
  );
}
