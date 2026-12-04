"""Financial arithmetic shared by the dashboard and analytics."""

from decimal import Decimal, localcontext

ZERO = Decimal(0)

# Stored inferred item amounts and inconsistent line calculations remain evidence.
KNOWN_ITEM_SQL = """i.line_total IS NOT NULL
    AND coalesce(json_extract(i.item_json,'$.line_total.status'),'') <> 'inferred'
    AND NOT EXISTS (SELECT 1 FROM json_each(r.review_json,'$.checks') c
        WHERE json_extract(c.value,'$.status')='inconsistent'
          AND json_extract(c.value,'$.name') LIKE 'Item ' || (i.position+1) || ':%')"""


def exact_add(left: Decimal, right: Decimal) -> Decimal:
    """Align both decimal scales and leave room for a carry."""
    scale = min(left.as_tuple().exponent, right.as_tuple().exponent)
    precision = max(left.adjusted(), right.adjusted(), 0) - scale + 2
    with localcontext() as context:
        context.prec = max(precision, 28)
        return left + right


def ratio(value: Decimal, divisor: Decimal | int, *, percent: bool = False) -> Decimal:
    """Use 40 significant digits for ratios that do not terminate."""
    with localcontext() as context:
        context.prec = 40
        return value * (100 if percent else 1) / divisor


class DecimalSum:
    """SQLite aggregate for TEXT decimals and its nonempty known row groups."""

    def __init__(self):
        self.value = ZERO

    def step(self, value):
        if value is not None:
            self.value = exact_add(self.value, Decimal(value))

    def finalize(self):
        return format(self.value, "f")


def money(currency: str, value: Decimal | str | None) -> str:
    if value is None:
        return "—"
    number = Decimal(value)
    shown = format(number, ",f")
    if "." not in shown:
        shown += ".00"
    elif len(shown.rpartition(".")[2]) == 1:
        shown += "0"
    return f"{currency} {shown}"


def mean_money(currency: str, value: Decimal | None) -> str:
    if value is None or len(format(value, "f").partition(".")[2]) <= 4:
        return money(currency, value)
    return f"≈ {currency} {value:,.4f}"
