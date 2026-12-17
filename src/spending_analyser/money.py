"""Formatting amounts, and optional exchange rates."""

import calendar
import json
import logging
import urllib.request
from datetime import date
from pathlib import Path
from typing import Dict, List

logger = logging.getLogger(__name__)

SYMBOLS = {"EUR": "€", "USD": "$", "GBP": "£", "INR": "₹"}
RATES_URL = (
    "https://www.cnb.cz/en/financial-markets/foreign-exchange-market/"
    "central-bank-exchange-rate-fixing/central-bank-exchange-rate-fixing/"
    "daily.txt?date={:%d.%m.%Y}"
)


def format_money(amount: float, currency: str, decimals: int = 2) -> str:
    # Rounding first keeps tiny negatives from showing as "-0".
    amount = round(amount, decimals) + 0.0
    number = f"{abs(amount):,.{decimals}f}"
    sign = "-" if amount < 0 else ""
    if currency == "CZK":
        return f"{sign}{number} Kč"
    symbol = SYMBOLS.get(currency)
    return f"{sign}{symbol}{number}" if symbol else f"{sign}{number} {currency}"


def month_name(month: str) -> str:
    year, number = month.split("-")
    return f"{calendar.month_name[int(number)]} {year}"


def short_month(month: str) -> str:
    year, number = month.split("-")
    return f"{calendar.month_abbr[int(number)]} {year[2:]}"


def rates_for(month: str, cache_folder: Path) -> Dict[str, float]:
    """Czech National Bank rates, as CZK per unit, at the end of a month.

    Returns an empty dict when offline: converted totals are an extra, and
    must never stop a report from being made.
    """
    year, number = map(int, month.split("-"))
    day = date(year, number, calendar.monthrange(year, number)[1])
    is_past = day < date.today()
    path = cache_folder / "rates" / f"{month}.json"
    if is_past and path.exists():
        return json.loads(path.read_text("utf-8"))
    try:
        url = RATES_URL.format(min(day, date.today()))
        with urllib.request.urlopen(url, timeout=5) as response:
            lines = response.read().decode("utf-8").splitlines()[2:]
        rates = {"CZK": 1.0}
        for line in lines:
            _, _, units, code, rate = line.split("|")
            rates[code] = float(rate.replace(",", "")) / float(units)
    except (OSError, ValueError):
        logger.warning("Exchange rates are not available right now")
        return {}
    if is_past:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rates), "utf-8")
    return rates


def convert(amount: float, currency: str, targets: List[str], rates: Dict[str, float]) -> List[str]:
    if currency not in rates:
        return []
    return [
        format_money(amount * rates[currency] / rates[t], t, 0)
        for t in targets
        if t in rates and t != currency
    ]
