# Hourly rates in several currencies — design (2026-12-12)

## Why

Projects now have their own currency. A member with a single rate can be priced only in projects of
that currency. The person managing members enters what the member gets in each currency themselves;
we convert nothing.

## Behaviour

- A member has one dated rate history per currency (for example 10 USD and, at the same time,
  30,000,000 rial per hour).
- Logged time is priced with the rate of the project's currency in force on the day of the log. A
  rate in another currency never ends it. No rate in that currency → the time is not counted.
- The members table shows the rate in force for every currency; the dialog marks each as current.
- Flag `multi_currency_hourly_rate`, on in all plans. Off → one rate in force per member, as before:
  a rate starting on a day replaces whatever starts that day, and the newest rate wins.

## Approaches

1. **A history per currency (chosen).** Changing the dollar rate leaves the rial rate alone.
2. One dated entry holding all currencies: every change re-enters all of them, and forgetting one
   silently stops pricing it.

## Changes

- Unique key of `member_hourly_rates` gains `currency` (migration db 0147; flag billing 0035).
- The rates list answers `multi_currency` so the client needs no flag lookup of its own.
