"""Money helpers. Amounts are always Decimal, rounded half up to the centavo."""
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal('0.00')
CENT = Decimal('0.01')


def round_money(amount):
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)
