# Project currency

Approved by the developer on 2026-12-12.

## Intent

Each project states which currency its financial calculations are in. Every money amount of the
project is labelled with it, and roll-ups across projects never add different currencies together.

## Decisions (developer)

- Currencies: the existing list only (IRR, USD, EUR, CNY, RUB, AED). Rial is shown as "rial" (not "million rial"); stored numbers are unchanged.
- Changing a project's currency relabels amounts. Nothing is converted. The user is warned first.
- The currency is set per project only. No workspace default. New projects start with IRR.
- Feature flag `project_currency`, enabled on every plan.

## Approaches

- **Project currency is the source; cost attributes follow it (chosen).** `Estimate.currency` stays
  and is kept equal to the project's, so spend, accuracy, analytics and dashboards keep working.
- Project currency as a default for new cost attributes only: amounts of one project could still be
  in several currencies. Rejected, it does not meet the request.
- Drop `Estimate.currency` and read the project's everywhere: same behaviour for the user, a much
  wider change and harder upstream merges. Rejected.

## Behaviour

- Set from the project card menu on the projects page, the create project form, and project
  settings (General). Project admins and workspace admins only.
- Changing it moves every cost attribute of the project to the new currency.
- The cost attribute form no longer asks for a currency; it uses the project's. The API refuses a
  cost attribute in another currency.
- Members' hourly rates keep their own currency. Time logged by a member whose rate is in another
  currency stays unpriced, as today.
- The home project report labels cost values with the currency.
- The team dashboard already keeps one line per currency. The company dashboard shows no amounts.
- Existing projects take the currency of their active cost attribute, else of their newest one,
  else IRR. Their other cost attributes are moved to that currency.
- Flag off for a plan: the currency controls are hidden and changes are refused; a cost attribute
  asks for its currency as before, and that choice is recorded as the project's.

## Non-goals

Exchange rates, conversion, a workspace default, new currencies, writing the currency through the
public v1 project API (it is returned there, read only).
