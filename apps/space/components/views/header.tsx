/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React from "react";
import { Link } from "react-router";
import { PlaneLockup } from "@plane/blocks/icons";

export function AuthHeader() {
  return (
    <div className="sticky top-0 flex w-full flex-shrink-0 items-center justify-between gap-6">
      {/* i18n-ignore: product name, matches the logo text */}
      <Link to="/" aria-label="Plane">
        <PlaneLockup height={20} width={95} className="text-primary" />
      </Link>
    </div>
  );
}
