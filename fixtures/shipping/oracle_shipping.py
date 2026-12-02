import unittest

CASES = (
    (0, 500),
    (1_500, 500),
    (4_999, 500),
    (5_000, 0),
    (5_001, 0),
    (15_000, 0),
)


class ShippingOracle(unittest.TestCase):
    def test_fees_across_the_threshold(self):
        from shipping import shipping_fee

        for subtotal, expected in CASES:
            with self.subTest(subtotal=subtotal):
                value = shipping_fee(subtotal)
                self.assertIsInstance(value, int)
                self.assertNotIsInstance(value, bool)
                self.assertEqual(value, expected)
