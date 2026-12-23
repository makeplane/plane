# Buying several months at once, with a discount set by the instance admin

Approved by the user on 2026-12-23. Builds on the public pricing page (same branch).

## Intent

A customer picks how many months to pay for, and a longer term costs less. The
instance admin changes the percentages without a release.

## What is sold

- Terms: 1, 2, 3, 6, 9 and 12 months. The list is fixed; the percentages are not.
- Starting percentages: 0, 0, 5, 10, 15, 20. One month is always 0.
- The admin may set 0 to 90 for the other five terms. One table for all plans.
- The discount applies to the whole amount (base price and seats), and the
  discount itself is rounded to whole thousands of toman.
- A month is 31 days, as today; 12 months are 365 days.
- The 12 month term replaces yearly sales. `yearly_price_toman` stays only for
  subscriptions already bought yearly. The quote and order APIs refuse
  `cycle=yearly`.

## Rules for a running period

- A renewal repeats the term, at the percentage the admin has set at that moment.
- Seats added during a period are priced at the percentage that period was bought
  with, for the time left.
- Changing a percentage never changes a period that is already paid.

## Feature flag

`multi_month_billing`, on by default and granted to every plan. It is read for the
plan being bought. Off: only the 1 month term is sold, and renewals fall back to
one month.

## Approaches considered

1. **A `months` number next to the existing cycle (chosen).** Old rows are one
   month, so nothing about them changes.
2. New cycle values (quarterly, half-yearly, ...). Every place that branches on the
   cycle would need each new value.
3. A discount only in the calculator. The amount shown would not be the amount
   charged.

Percentages: a small table edited in the admin panel (the user's choice) rather
than constants in the code.
