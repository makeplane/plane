# Public pricing page and cart

Approved by the user on 2026-12-23.

## Why

A visitor cannot see plans or prices before signing in. They should be able to compare plans,
work out the cost and put a plan in a cart, then pay after they have an account and a workspace.

## What

- `/pricing` in the web app, no sign-in. Linked from the sign-in and sign-up header.
- Plan cards side by side, and a comparison table built from the real feature flags: rows where
  plans differ come first, rows that are the same in every plan are collapsed, internal flags are
  left out.
- Calculator: seats, monthly or yearly (when the plan offers it). The amount comes from the server,
  from the same formula that invoices an order.
- Cart: one item (plan, seats, cycle), kept in the browser. Choosing another plan replaces it.
  Plans are the only thing sold, and a workspace has one plan.
- After sign-up and workspace creation the workspace shows "your cart" to people who may change the
  plan (admins and project managers). Checkout opens with the plan, seats and cycle filled in. The
  price is worked out again there. The cart is cleared once a payment order is created.
- Server: two anonymous read-only endpoints (plan catalogue with comparison, catalogue quote) with
  their own request limit. They never read or return anything about a workspace or a user.
- Flag `public_pricing`, on by default. Turning its default off hides the page (404).
- `pricing` becomes a reserved workspace slug.

## Not in this change

- Server-side cart, abandoned-cart follow-up, paying before signing up.
- The comparison table on the signed-in `/billing` page stays as it is.

## Approaches considered

- Cart in the browser (chosen): no new tables, no anonymous writes; the cart does not follow the
  visitor to another device.
- Cart on the server: cross-device and measurable, but needs anonymous writes and cleanup.
- Pay before sign-up: money would arrive before there is an account or workspace to attach it to.
