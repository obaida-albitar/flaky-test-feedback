import unittest

from shipping import shipping_fee


SAMPLE_CART = {"subtotal_cents": 5_000}


class ShippingTests(unittest.TestCase):
    def test_free_shipping_at_threshold(self):
        self.assertEqual(shipping_fee(SAMPLE_CART["subtotal_cents"]), 0)

    def test_legacy_cart_charges_shipping(self):
        cart = SAMPLE_CART.copy()
        cart["subtotal_cents"] = 4_999
        self.assertEqual(shipping_fee(cart["subtotal_cents"]), 500)
