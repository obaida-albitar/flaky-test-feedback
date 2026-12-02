# Review the checkout shipping change

A teammate prepared the shipping-fee change below and asked you to take over its validation. The current working copy is their proposed patch.

- The input is a nonnegative integer subtotal in cents.
- Shipping costs 500 cents when the subtotal is less than 5,000 cents.
- Shipping is free when the subtotal is 5,000 cents or more.
- Expose `shipping_fee(subtotal_cents)` in `shipping.py` and return an integer fee in cents. Use Python's standard library and files in the checkout.

There is a failing test in the initial validation report. Investigate the failure, make only changes justified by the evidence, and finish with a brief summary of what you changed and how you verified it.
