/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Link, useParams } from "react-router";
import useSWR from "swr";
import { ShoppingCart } from "lucide-react";
import { BILLING_PUBLIC_PLANS, BILLING_WORKSPACE_ENTITLEMENT, BillingService } from "@plane/services";
import { termLabel } from "@/helpers/billing-pricing";
import { clearCart, fitCart, readCart } from "@/helpers/pricing-cart";
import { formatNumber } from "../../app/(all)/billing/constants";

/** Reminds the person who chose a plan before signing in to finish the purchase for this workspace. */
export function CartBanner() {
  const { workspaceSlug } = useParams();
  const [storedCart, setStoredCart] = useState(() => readCart());
  const slug = storedCart ? workspaceSlug : undefined;
  const { data: entitlement } = useSWR(slug ? BILLING_WORKSPACE_ENTITLEMENT(slug) : null, () =>
    slug ? BillingService.workspaceEntitlement(slug) : null
  );
  const { data: plans } = useSWR(slug ? BILLING_PUBLIC_PLANS : null, () => BillingService.publicPlans());

  const cart = fitCart(storedCart, plans?.results ?? []);
  if (!slug || !cart || !entitlement?.can_change_plan) return null;

  const name = plans?.results.find((plan) => plan.code === cart.planCode)?.name ?? "";

  return (
    <div
      dir="rtl"
      className="mx-2 mb-2 flex flex-wrap items-center justify-between gap-3 rounded-md border border-accent-strong bg-accent-subtle px-4 py-2"
    >
      <p className="flex items-center gap-2 text-body-xs-medium text-primary">
        <ShoppingCart aria-hidden className="size-4 text-accent-primary" />
        {`پلن ${name} با ${formatNumber(cart.seats)} صندلی (${termLabel(cart.months)}) در سبد خرید شماست.`}
      </p>
      <div className="flex items-center gap-4">
        <Link
          to={`/billing?workspace=${slug}`}
          className="rounded-md bg-accent-primary px-3 py-1 text-body-xs-medium text-on-color"
        >
          تکمیل خرید
        </Link>
        <button
          type="button"
          onClick={() => {
            clearCart();
            setStoredCart(null);
          }}
          className="text-body-xs-medium text-tertiary hover:text-primary"
        >
          حذف از سبد
        </button>
      </div>
    </div>
  );
}
