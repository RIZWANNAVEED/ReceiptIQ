"""Read a consistent dashboard snapshot using exact SQL aggregates."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from receiptiq.analytics import read_connection
from receiptiq.analytics_money import KNOWN_ITEM_SQL, DecimalSum


@dataclass(frozen=True)
class Dashboard:
    receipts: int = 0
    categorized: int = 0
    attention: int = 0
    currencies: tuple[dict, ...] = ()
    recent: tuple[dict, ...] = ()
    spending: tuple[dict, ...] = ()
    issues: tuple[dict, ...] = ()


# Stored item conflicts are the same Phase 6 checks used by receipt review.
ISSUES = """WITH flags AS (
    SELECT r.id, r.merchant, r.transaction_date, r.grand_total IS NULL AS missing_total,
           (r.transaction_date IS NULL OR coalesce(r.merchant, '')='' OR coalesce(r.currency, '')=''
            OR NOT EXISTS(SELECT 1 FROM receipt_items i WHERE i.receipt_id=r.id)
            OR EXISTS(SELECT 1 FROM receipt_items i WHERE i.receipt_id=r.id AND i.line_total IS NULL)) AS incomplete,
           EXISTS (SELECT 1 FROM json_each(r.review_json,'$.checks') c
                   WHERE json_extract(c.value,'$.status')='inconsistent') AS arithmetic,
           EXISTS (SELECT 1 FROM receipt_items i WHERE i.receipt_id=r.id AND i.category='other') AS uncategorized
    FROM receipts r
)
"""


def snapshot(
    path: Path, date_from: date | None = None, date_to: date | None = None
) -> Dashboard:
    """Return grouped amounts and at most six recent records/issues, without OCR or caching."""
    if not path.is_file():
        return Dashboard()
    window = "((? IS NULL AND ? IS NULL) OR (transaction_date IS NOT NULL AND (? IS NULL OR transaction_date>=?) AND (? IS NULL OR transaction_date<=?)))"
    start = date_from.isoformat() if date_from else None
    end = date_to.isoformat() if date_to else None
    params = (start, end, start, start, end, end)
    with read_connection(path) as connection:
        if connection is None:
            return Dashboard()
        connection.create_aggregate("exact_sum", 1, DecimalSum)
        receipts = connection.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]
        categorized = connection.execute(
            "SELECT COUNT(*) FROM receipt_items WHERE category<>'other'"
        ).fetchone()[0]
        currencies = connection.execute(
            f"""SELECT upper(currency) AS currency,exact_sum(grand_total) AS total,COUNT(grand_total) AS priced,
            exact_sum(CASE WHEN {window} THEN grand_total END) AS period_total,
            COUNT(CASE WHEN {window} THEN grand_total END) AS period_count
            FROM receipts WHERE length(currency)=3 AND upper(currency) NOT GLOB '*[^A-Z]*'
            GROUP BY upper(currency) ORDER BY upper(currency)""",
            (*params, *params),
        )
        amounts = tuple(map(dict, currencies))
        recent = tuple(
            map(
                dict,
                connection.execute("""SELECT id,merchant,transaction_date,grand_total,currency,dominant
            FROM receipts ORDER BY created_at DESC,id DESC LIMIT 6"""),
            )
        )
        conditions = " WHERE missing_total OR incomplete OR arithmetic OR uncategorized"
        attention = connection.execute(
            ISSUES + "SELECT COUNT(*) FROM flags" + conditions
        ).fetchone()[0]
        issues = tuple(
            map(
                dict,
                connection.execute(
                    ISSUES
                    + "SELECT * FROM flags"
                    + conditions
                    + " ORDER BY id DESC LIMIT 6"
                ),
            )
        )
        spending = tuple(
            map(
                dict,
                connection.execute(
                    f"""SELECT upper(r.currency) AS currency,i.category,exact_sum(i.line_total) AS amount,
            COUNT(*) AS items FROM receipt_items i JOIN receipts r ON r.id=i.receipt_id
            WHERE r.currency IS NOT NULL AND {window} AND {KNOWN_ITEM_SQL}
            GROUP BY upper(r.currency),i.category ORDER BY upper(r.currency),i.category""",
                    params,
                ),
            )
        )
    return Dashboard(
        receipts, categorized, attention, amounts, recent, spending, issues
    )
