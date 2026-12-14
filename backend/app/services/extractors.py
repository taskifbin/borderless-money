"""Small, testable extractors for public exchange-rate sources."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser


def extract_json_rate(payload: dict, source: str, dest: str) -> Decimal:
    rates = payload.get("rates")
    if not isinstance(rates, dict) or dest not in rates:
        raise ValueError(f"Missing exchange rate for {source}/{dest}")
    try:
        rate = Decimal(str(rates[dest]))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid exchange rate for {source}/{dest}") from exc
    if not rate.is_finite() or rate <= 0:
        raise ValueError(f"Invalid exchange rate for {source}/{dest}")
    return rate


class _TableRows(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row:
                self.rows.append(self._row)
            self._row = None
            self._cell = None


def extract_bangladesh_bank_usd_bdt(html: str) -> Decimal:
    """Extract the USD/BDT bank reference row from the published HTML tables."""
    parser = _TableRows()
    parser.feed(html)
    for row in parser.rows:
        if not row or row[0].strip().upper() not in ("USD", "USD/BDT"):
            continue
        for value in row[1:]:
            try:
                rate = Decimal(value.replace(",", "").strip())
            except InvalidOperation:
                continue
            if rate.is_finite() and rate > 0:
                return rate
    raise ValueError("Bangladesh Bank USD/BDT rate row was not found")
