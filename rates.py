"""Exact exchange quotes, whole-orb carry and boss reward bounds."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from math import ceil, floor

MAX_E = 2**63 - 1  # SQLite INTEGER


def _number(raw) -> Decimal:
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        raise ValueError("Enter a number in each field.") from None
    if not value.is_finite() or value.copy_abs() > MAX_E:
        raise ValueError("Enter a smaller, finite number.")
    if value and value.adjusted() < -19:
        raise ValueError("That number is too small to use.")
    return value or Decimal(0)


def _nearest_e(value: Fraction) -> int:
    """Round positive quantities to whole orbs, with ties rounded up."""
    return max(1, floor(value + Fraction(1, 2)))


@dataclass(frozen=True)
class Quote:
    """The entered rate in orbs per RM, or RM per orb when inverse is true."""

    value: Decimal
    inverse: bool = False

    def __post_init__(self):
        value = _number(self.value)
        if value <= 0:
            raise ValueError("Use positive D and E rates.")
        object.__setattr__(self, "value", value)
        object.__setattr__(self, "inverse", bool(self.inverse))

    @property
    def orbs_per_rm(self) -> Fraction:
        amount = Fraction(self.value)
        return 1 / amount if self.inverse else amount

    def reciprocal(self) -> Decimal:
        """Preview the other direction. Keep the original quote for calculations."""
        return Decimal(1) / self.value


@dataclass(frozen=True, init=False)
class Rates:
    divine: Quote
    exalted: Quote
    min_rm: Decimal
    max_rm: Decimal
    e_per_d: int
    min_e: int
    max_e: int

    def __init__(self, d_per_rm=1, e_per_rm=100, min_rm=1, max_rm=3):
        divine = d_per_rm if isinstance(d_per_rm, Quote) else Quote(d_per_rm)
        exalted = e_per_rm if isinstance(e_per_rm, Quote) else Quote(e_per_rm)
        low, high = _number(min_rm), _number(max_rm)
        if low < 0 or low > high:
            raise ValueError("Use a minimum from 0 up to the maximum RM.")

        # A reciprocal can repeat. Keep the fractions exact through every
        # whole-orb boundary, including half-orb ties on fixed drops.
        unit = exalted.orbs_per_rm
        carry = _nearest_e(unit / divine.orbs_per_rm)
        if low == high and low > 0:
            first = last = _nearest_e(Fraction(low) * unit)
        else:
            first = max(1, ceil(Fraction(low) * unit))
            last = floor(Fraction(high) * unit)
        if first > last:
            raise ValueError("Include at least one positive whole E in the range.")
        if max(last, carry) > MAX_E:
            raise ValueError("The converted amount is too large.")

        object.__setattr__(self, "divine", divine)
        object.__setattr__(self, "exalted", exalted)
        object.__setattr__(self, "min_rm", low)
        object.__setattr__(self, "max_rm", high)
        object.__setattr__(self, "e_per_d", carry)
        object.__setattr__(self, "min_e", first)
        object.__setattr__(self, "max_e", last)

    @property
    def d_per_rm(self) -> Decimal:
        return self.divine.reciprocal() if self.divine.inverse else self.divine.value

    @property
    def e_per_rm(self) -> Decimal:
        return self.exalted.reciprocal() if self.exalted.inverse else self.exalted.value

    @property
    def raw_e_per_d(self) -> Decimal:
        rate = self.exalted.orbs_per_rm / self.divine.orbs_per_rm
        return Decimal(rate.numerator) / rate.denominator

    def split(self, total_e: int) -> tuple[int, int]:
        return divmod(total_e, self.e_per_d)
