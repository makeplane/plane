/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Link } from "react-router";
import useSWR from "swr";
import { Check, Minus, Plus, ShoppingCart } from "lucide-react";
import { Button } from "@makeplane/propel/components/button";
import { BILLING_PUBLIC_PRICING, BILLING_PUBLIC_QUOTE, BillingService } from "@plane/services";
import type { TPublicPlan } from "@plane/types";
import { LogoSpinner } from "@/components/common/logo-spinner";
import { defaultSeats, effectiveTerm, termLabel } from "@/helpers/billing-pricing";
import { clearCart, fitCart, readCart, saveCart } from "@/helpers/pricing-cart";
import type { TPricingCart } from "@/helpers/pricing-cart";
import { formatNumber, formatToman, getErrorMessage } from "../../app/(all)/billing/constants";
import { ComparisonTable } from "./comparison-table";
import { TermSelector } from "./term-selector";

/** The server's price for a choice; the same request backs the calculator and the cart. */
const usePublicQuote = (choice: TPricingCart | null) =>
  useSWR(choice ? BILLING_PUBLIC_QUOTE(choice.planCode, choice.seats, choice.months) : null, () =>
    choice ? BillingService.publicPlanQuote(choice.planCode, { months: choice.months, seats: choice.seats }) : null
  );

export function PricingView() {
  const { data, error, isLoading } = useSWR(BILLING_PUBLIC_PRICING, () => BillingService.publicPricing());
  const [pickedMonths, setPickedMonths] = useState<number | null>(null);
  const [selection, setSelection] = useState<{ planCode: string; seats: number } | null>(null);
  const [storedCart, setStoredCart] = useState<TPricingCart | null>(() => readCart());

  if (isLoading) {
    return (
      <div className="grid min-h-screen w-full place-items-center">
        <LogoSpinner />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="mx-auto flex w-full max-w-xl flex-col items-center gap-4 px-4 py-20 text-center">
        <p className="text-body-md-medium text-primary">
          {getErrorMessage(error, "دریافت فهرست پلن‌ها ناموفق بود. لطفاً دوباره تلاش کنید.")}
        </p>
        <Link to="/" className="text-body-xs-medium text-accent-primary hover:underline">
          ورود به Projia
        </Link>
      </div>
    );
  }

  const { plans, comparison } = data;
  const cart = fitCart(storedCart, plans);
  const selected =
    plans.find((plan) => plan.code === selection?.planCode) ??
    plans.find((plan) => plan.code === cart?.planCode) ??
    plans[0];

  if (!selected) {
    return <p className="px-4 py-20 text-center text-body-md-medium text-secondary">فعلاً پلنی برای فروش نیست.</p>;
  }

  const seats =
    selection?.planCode === selected.code
      ? selection.seats
      : cart?.planCode === selected.code
        ? cart.seats
        : defaultSeats(selected);

  const months = effectiveTerm(selected, pickedMonths ?? cart?.months ?? 1);

  const addToCart = (item: TPricingCart) => {
    saveCart(item);
    setStoredCart(item);
  };
  const removeFromCart = () => {
    clearCart();
    setStoredCart(null);
  };

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-10 px-4 py-8 text-start sm:px-6 lg:px-8">
      <header className="flex items-center justify-between border-b border-subtle pb-4">
        <span className="text-h5-medium text-primary">Projia</span>
        <Link to="/" className="text-body-xs-medium text-accent-primary hover:underline">
          ورود به حساب
        </Link>
      </header>

      <div className="flex flex-col items-center gap-3 text-center">
        <h1 className="text-h3-medium text-primary">پلن‌ها و قیمت‌های Projia</h1>
        <p className="max-w-2xl text-body-sm-regular text-tertiary">
          پلن‌ها را مقایسه کنید، هزینهٔ تیم خود را حساب کنید و پلن دلخواه را به سبد خرید اضافه کنید.
        </p>
      </div>

      {cart && <CartPanel cart={cart} plans={plans} onRemove={removeFromCart} />}

      <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
        {plans.map((plan) => (
          <PlanCard
            key={plan.code}
            plan={plan}
            isSelected={plan.code === selected.code}
            onSelect={() => setSelection({ planCode: plan.code, seats: defaultSeats(plan) })}
          />
        ))}
      </div>

      <Calculator
        plan={selected}
        seats={seats}
        months={months}
        onMonths={setPickedMonths}
        onSeats={(next) => setSelection({ planCode: selected.code, seats: next })}
        onAdd={addToCart}
      />

      <ComparisonTable plans={plans} rows={comparison} />
    </div>
  );
}

function PlanCard({ plan, isSelected, onSelect }: { plan: TPublicPlan; isSelected: boolean; onSelect: () => void }) {
  const price = plan.monthly_price_toman;
  const seatPrice = plan.per_seat_price_toman;
  const isFree = price === 0 && seatPrice === 0;
  const bestDiscount = Math.max(0, ...plan.terms.map((term) => term.discount_percent));

  return (
    <div
      className={`flex flex-col justify-between gap-5 rounded-lg border bg-layer-2 p-6 ${
        isSelected ? "border-accent-strong" : "border-subtle"
      }`}
    >
      <div className="flex flex-col gap-3">
        <h2 className="text-h5-medium text-primary">{plan.name}</h2>
        {plan.description && <p className="text-body-xs-regular text-tertiary">{plan.description}</p>}
        <div className="border-t border-subtle pt-3">
          <span className="text-h3-medium text-primary">{isFree ? "رایگان" : formatNumber(price)}</span>
          {!isFree && <span className="ms-1.5 text-caption-md-regular text-tertiary">تومان / ماهانه</span>}
          {seatPrice > 0 && (
            <p className="mt-1 text-caption-md-regular text-tertiary">
              {`+ ${formatToman(seatPrice)} ماهانه به ازای هر صندلی${plan.included_seats > 0 ? " اضافه" : ""}`}
            </p>
          )}
          {!isFree && bestDiscount > 0 && (
            <p className="mt-1 text-caption-md-medium text-success-primary">
              {`تا ${formatNumber(bestDiscount)}٪ تخفیف برای خرید چندماهه`}
            </p>
          )}
        </div>
        <ul className="flex flex-col gap-2 text-body-xs-regular text-tertiary">
          {[
            plan.included_seats > 0
              ? `شامل ${formatNumber(plan.included_seats)} صندلی (حداکثر ${formatNumber(plan.max_seats)})`
              : `تا ${formatNumber(plan.max_seats)} صندلی`,
            ...plan.features,
          ].map((line) => (
            <li key={line} className="flex items-center gap-2">
              <Check aria-hidden className="size-4 shrink-0 text-success-primary" />
              <span>{line}</span>
            </li>
          ))}
        </ul>
      </div>
      <Button
        variant={isSelected ? "primary" : "secondary"}
        size="md"
        stretch="full"
        type="button"
        onClick={onSelect}
        label="محاسبهٔ هزینه"
      />
    </div>
  );
}

function Calculator({
  plan,
  seats,
  months,
  onMonths,
  onSeats,
  onAdd,
}: {
  plan: TPublicPlan;
  seats: number;
  months: number;
  onMonths: (months: number) => void;
  onSeats: (seats: number) => void;
  onAdd: (item: TPricingCart) => void;
}) {
  const isValid = seats >= plan.min_seats && seats <= plan.max_seats;
  const { data, error } = usePublicQuote(isValid ? { planCode: plan.code, seats, months } : null);
  const stepClass =
    "flex size-9 items-center justify-center rounded-md border border-subtle bg-layer-2 text-secondary disabled:opacity-40";

  return (
    <div className="grid grid-cols-1 gap-6 rounded-lg border border-subtle bg-layer-2 p-6 lg:grid-cols-2">
      <div className="flex flex-col gap-3">
        <h2 className="text-h5-medium text-primary">{`محاسبهٔ هزینه: پلن ${plan.name}`}</h2>
        <label htmlFor="pricing-seats" className="text-body-xs-medium text-secondary">
          تعداد صندلی (کاربران تیم)
        </label>
        <div className="flex items-center gap-3">
          <button
            type="button"
            aria-label="کاهش صندلی"
            className={stepClass}
            disabled={seats <= plan.min_seats}
            onClick={() => onSeats(Math.max(plan.min_seats, seats - 1))}
          >
            <Minus className="size-4" />
          </button>
          <input
            id="pricing-seats"
            type="number"
            min={plan.min_seats}
            max={plan.max_seats}
            value={seats}
            onChange={(event) => {
              const next = Number.parseInt(event.target.value, 10);
              if (Number.isFinite(next)) onSeats(next);
            }}
            className="h-9 w-24 rounded-md border border-subtle bg-layer-2 text-center text-body-sm-medium text-primary outline-none focus:border-accent-strong"
          />
          <button
            type="button"
            aria-label="افزایش صندلی"
            className={stepClass}
            disabled={seats >= plan.max_seats}
            onClick={() => onSeats(Math.min(plan.max_seats, seats + 1))}
          >
            <Plus className="size-4" />
          </button>
        </div>
        <p className={`text-caption-md-regular ${isValid ? "text-tertiary" : "text-danger-primary"}`}>
          {`حداقل ${formatNumber(plan.min_seats)} و حداکثر ${formatNumber(plan.max_seats)} صندلی.`}
        </p>
        <TermSelector terms={plan.terms} value={months} onChange={onMonths} />
      </div>

      <div className="flex flex-col justify-between gap-4 rounded-lg border border-subtle bg-layer-1 p-5">
        {error ? (
          <p className="text-caption-md-regular text-danger-primary">
            {getErrorMessage(error, "محاسبهٔ مبلغ ممکن نیست.")}
          </p>
        ) : (
          <dl className="flex flex-col gap-2 text-caption-md-regular">
            <div className="flex justify-between">
              <dt className="text-tertiary">{`قیمت پایه (${termLabel(months)})`}</dt>
              <dd className="text-secondary">{data ? formatToman(data.base_price_toman) : "…"}</dd>
            </div>
            {!!data?.extra_seats && (
              <div className="flex justify-between">
                <dt className="text-tertiary">{`صندلی‌ها (${formatNumber(data.extra_seats)} صندلی)`}</dt>
                <dd className="text-secondary">{formatToman(data.extra_seats_total_toman)}</dd>
              </div>
            )}
            {!!data?.term_discount_toman && (
              <div className="flex justify-between">
                <dt className="text-tertiary">
                  {`تخفیف خرید ${termLabel(data.months)} (${formatNumber(data.discount_percent)}٪)`}
                </dt>
                <dd className="text-success-primary">{formatToman(data.term_discount_toman)}</dd>
              </div>
            )}
            <div className="mt-2 flex justify-between border-t border-subtle pt-3">
              <dt className="text-body-xs-medium text-secondary">مبلغ کل</dt>
              <dd className="text-body-md-medium text-accent-primary">{data ? formatToman(data.total_toman) : "…"}</dd>
            </div>
          </dl>
        )}
        <Button
          variant="primary"
          size="lg"
          stretch="full"
          type="button"
          disabled={!isValid || !data || !!error}
          onClick={() => onAdd({ planCode: plan.code, seats, months })}
          label="افزودن به سبد خرید"
        />
      </div>
    </div>
  );
}

function CartPanel({ cart, plans, onRemove }: { cart: TPricingCart; plans: TPublicPlan[]; onRemove: () => void }) {
  const { data } = usePublicQuote(cart);
  const name = plans.find((plan) => plan.code === cart.planCode)?.name ?? "";

  return (
    <section
      aria-label="سبد خرید"
      className="flex flex-col gap-4 rounded-lg border border-accent-strong bg-accent-subtle p-5 sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex items-center gap-3">
        <ShoppingCart aria-hidden className="size-5 text-accent-primary" />
        <div>
          <p className="text-body-sm-medium text-primary">{`پلن ${name}، ${formatNumber(cart.seats)} صندلی، ${termLabel(cart.months)}`}</p>
          <p className="text-caption-md-regular text-tertiary">{data ? formatToman(data.total_toman) : "…"}</p>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-4">
        <Link to="/sign-up" className="rounded-md bg-accent-primary px-4 py-2 text-body-xs-medium text-on-color">
          ثبت‌نام و تکمیل خرید
        </Link>
        <Link to="/" className="text-body-xs-medium text-accent-primary hover:underline">
          حساب دارم
        </Link>
        <button type="button" onClick={onRemove} className="text-body-xs-medium text-tertiary hover:text-primary">
          حذف از سبد
        </button>
      </div>
    </section>
  );
}
