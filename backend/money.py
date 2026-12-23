"""Finance uses decimal arithmetic and rounds to the nearest centime, ties up."""
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")


def money(value):
    amount = Decimal(str(value))
    if not amount.is_finite():
        raise ValueError("Montant non fini")
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def compute_tva(ht, tva_pct):
    base = money(ht)
    tax = money(base * Decimal(str(tva_pct)) / 100)
    return float(tax), float(base + tax)
