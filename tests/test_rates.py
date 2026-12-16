import unittest
from decimal import Decimal, Inexact, localcontext

from rates import MAX_E, Quote, Rates


class QuoteTests(unittest.TestCase):
    def test_preview_keeps_the_source_value_and_direction(self):
        source = Quote("0.0300", inverse=True)
        self.assertEqual(source.reciprocal(), Decimal(100) / 3)
        self.assertEqual(str(source.value), "0.0300")
        self.assertTrue(source.inverse)
        self.assertEqual(Quote(0.7).value, Decimal("0.7"))
        self.assertEqual(Quote("40").reciprocal(), Decimal("0.025"))

    def test_each_orb_can_be_quoted_independently(self):
        for divine in ("0.4", Quote("2.5", inverse=True)):
            for exalted in (40, Quote(".025", inverse=True)):
                with self.subTest(divine=divine, exalted=exalted):
                    rates = Rates(d_per_rm=divine, e_per_rm=exalted)
                    self.assertEqual(rates.divine.inverse, isinstance(divine, Quote))
                    self.assertEqual(rates.exalted.inverse, isinstance(exalted, Quote))
                    self.assertEqual(rates.d_per_rm, Decimal("0.4"))
                    self.assertEqual(rates.e_per_rm, Decimal(40))
                    self.assertEqual(rates.raw_e_per_d, Decimal(100))
                    self.assertEqual(rates.split(250), (2, 50))
                    self.assertEqual((rates.min_e, rates.max_e), (40, 120))
        self.assertEqual(Rates(), Rates(Quote(1), Quote(100)))

    def test_repeating_reciprocals_preserve_boundaries_and_half_ties(self):
        # Any intermediate conversion of 1/3 or 1/6 to a decimal fails here.
        with localcontext() as ctx:
            ctx.traps[Inexact] = True
            for cost in (3, 6):
                rates = Rates(Quote(2 * cost, True), Quote(cost, True), cost, 2 * cost)
                self.assertEqual((rates.min_e, rates.max_e), (1, 2))
                self.assertEqual(rates.raw_e_per_d, Decimal(2))
            carry = Rates(Quote(6, True), "1.75")
            self.assertEqual(carry.raw_e_per_d, Decimal("10.5"))
            self.assertEqual(carry.e_per_d, 11)
            fixed = Rates(1, Quote(".03", True), ".045", ".045")
            self.assertEqual((fixed.min_e, fixed.max_e), (2, 2))

    def test_small_rm_costs_and_zero_lower_bound(self):
        cost = Quote(".00000001", inverse=True)
        rates = Rates(Quote(".00000072", True), cost, 0, ".00000002")
        self.assertEqual(rates.split(145), (2, 1))
        self.assertEqual((rates.min_e, rates.max_e), (1, 2))
        tiny = Rates(1, cost, ".000000001", ".000000001")
        self.assertEqual((tiny.min_e, tiny.max_e), (1, 1))

    def test_invalid_and_out_of_range_inverse_quotes(self):
        for raw in ("", "NaN", "Infinity", -1, 0, ".0", MAX_E + 1):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                Quote(raw, inverse=True)
        with self.assertRaises(ValueError):
            Rates(1, Quote("1e-19", inverse=True))
        with self.assertRaises(ValueError):
            Rates(1, Quote(".01", inverse=True), 0, 0)


if __name__ == "__main__":
    unittest.main()
