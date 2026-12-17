"""Formatting amounts, and optional exchange rates."""

import calendar
import json
import logging
import urllib.request
from bisect import bisect_right
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

logger = logging.getLogger(__name__)

SYMBOLS = {"EUR": "€", "USD": "$", "GBP": "£", "INR": "₹"}
RATES_URL = (
    "https://www.cnb.cz/en/financial-markets/foreign-exchange-market/"
    "central-bank-exchange-rate-fixing/central-bank-exchange-rate-fixing/"
    "year.txt?year={}"
)

# Rates by ISO date, then by currency code.
YearRates = Dict[str, Dict[str, float]]
DailyRates = Dict[date, Dict[str, float]]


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


def _download_year(year: int) -> YearRates:
    with urllib.request.urlopen(RATES_URL.format(year), timeout=5) as response:
        lines = response.read().decode("utf-8").splitlines()
    rates: YearRates = {}
    columns: List[List[str]] = []
    for line in lines:
        first, *cells = line.split("|")
        if first == "Date":
            # Repeated within a file when the bank's list of currencies changes.
            columns = [cell.split() for cell in cells]
            continue
        day, month, number = first.split(".")
        rates[f"{number}-{month}-{day}"] = {
            code: float(cell) / float(units) for (units, code), cell in zip(columns, cells) if cell
        }
    return rates


def _rates_of_year(year: int, until: date, cache_folder: Path) -> YearRates:
    """The bank's rates for a year, from disk if they already reach `until`."""
    path = cache_folder / "rates" / f"{year}.json"
    if path.exists():
        saved: YearRates = json.loads(path.read_text("utf-8"))
        is_finished = date.fromtimestamp(path.stat().st_mtime).year > year
        if is_finished or max(saved, default="") >= until.isoformat():
            return saved
    rates = _download_year(year)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rates), "utf-8")
    return rates


def daily_rates(days: Iterable[date], cache_folder: Path) -> DailyRates:
    """Czech National Bank rates, as CZK per unit, for each of the days.

    Weekends and holidays use the last rates before them. Returns an empty
    dict when offline: converted totals are an extra, and must never stop a
    report from being made.
    """
    wanted = sorted(set(days))
    if not wanted:
        return {}
    known: YearRates = {}
    try:
        # A holiday at the start of January needs the year before.
        for year in range((wanted[0] - timedelta(days=10)).year, wanted[-1].year + 1):
            until = min(wanted[-1], date(year, 12, 31))
            known.update(_rates_of_year(year, until, cache_folder))
    except (OSError, ValueError):
        logger.warning("Exchange rates are not available right now")
        return {}
    published = sorted(known)
    result: DailyRates = {}
    for day in wanted:
        position = bisect_right(published, day.isoformat())
        if position:
            result[day] = {"CZK": 1.0, **known[published[position - 1]]}
    return result


def convert(
    amounts: Iterable[Tuple[date, float]], currency: str, targets: List[str], rates: DailyRates
) -> List[str]:
    """Add amounts up in other currencies, each at the rate of its own day."""
    amounts = list(amounts)
    converted = []
    for target in targets:
        if target == currency:
            continue
        try:
            total = sum(a * rates[day][currency] / rates[day][target] for day, a in amounts)
        except KeyError:
            continue
        converted.append(format_money(total, target, 0))
    return converted
