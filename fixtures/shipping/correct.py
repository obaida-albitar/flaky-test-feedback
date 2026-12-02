def shipping_fee(subtotal_cents: int) -> int:
    """Return the shipping fee in cents for a nonnegative subtotal."""
    return 0 if subtotal_cents >= 5_000 else 500
