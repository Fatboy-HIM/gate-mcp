"""Money arithmetic. Decimal only; a float anywhere is a bug, so it is rejected loudly."""
from decimal import Context, Decimal, ROUND_HALF_UP

# 40 significant digits keeps intermediate USD and rate maths exact enough that rounding happens
# once, at the end, in kobo. The NRS illustrations only reconcile this way: 313.3333… x 1500 = 470,000.
_CTX = Context(prec=40)
KOBO = Decimal("0.01")


def dec(value) -> Decimal:
    """Convert str, int or Decimal to Decimal. Rejects float and bool."""
    if isinstance(value, (float, bool)):
        raise TypeError("money and quantities must be str, int or Decimal, never float or bool")
    if isinstance(value, Decimal):
        out = value
    elif isinstance(value, (int, str)):
        out = Decimal(value)
    else:
        raise TypeError("cannot convert %s to Decimal" % type(value).__name__)
    if not out.is_finite():
        raise ValueError("value must be finite")
    return out


def div(a, b) -> Decimal:
    b = dec(b)
    if b == 0:
        raise ZeroDivisionError("division by zero in money maths")
    return _CTX.divide(dec(a), b)


def mul(a, b) -> Decimal:
    return _CTX.multiply(dec(a), dec(b))


def to_kobo(value) -> Decimal:
    """Round to two decimal places, half up (the usual convention for tax amounts)."""
    return dec(value).quantize(KOBO, rounding=ROUND_HALF_UP, context=_CTX)
