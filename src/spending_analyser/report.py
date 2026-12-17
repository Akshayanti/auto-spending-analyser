"""Builds the monthly report as a web page and as a plain text table."""

from pathlib import Path
from typing import Any, Dict, List, Optional

from jinja2 import Environment, PackageLoader, select_autoescape

from . import charts
from .categories import normalise
from .money import convert, daily_rates, format_money, month_name, short_month
from .store import Ledger
from .summary import MonthSummary, category_changes, previous_months

MAX_CATEGORY_CHARTS = 6


def anchor(name: str) -> str:
    return "category-" + "-".join(
        "".join(c if c.isalnum() else " " for c in normalise(name)).split()
    )


def _environment() -> Environment:
    environment = Environment(
        loader=PackageLoader(__package__, "templates"),
        autoescape=select_autoescape(["html"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    environment.filters.update(money=format_money, month_name=month_name, anchor=anchor)
    return environment


ENVIRONMENT = _environment()


def build_context(ledger: Ledger, month: str, cache_folder: Path) -> Dict[str, Any]:
    settings = ledger.settings
    currency = settings.currency
    summary = ledger.summary(month)
    available = set(ledger.months)
    wanted = previous_months(month, settings.history_months)
    # Start at the first month with data, but keep later gaps visible.
    first = next((i for i, m in enumerate(wanted) if m in available), len(wanted) - 1)
    months = wanted[first:]
    history = [ledger.summary(m) if m in available else None for m in months]

    before_month = previous_months(month, 2)[0]
    before = ledger.summary(before_month) if before_month in available else None

    rates = (
        daily_rates((t.date for t in summary.counted), cache_folder) if settings.also_show else {}
    )
    large = sorted(
        (t for t in summary.counted if t.abs_amount > settings.large_transaction),
        key=lambda t: -t.abs_amount,
    )
    context: Dict[str, Any] = {
        "summary": summary,
        "currency": currency,
        "before": before,
        "changes": category_changes(summary, before) if before else [],
        "large": large,
        "large_limit": settings.large_transaction,
        "also": {
            name: convert(amounts, currency, settings.also_show, rates)
            for name, amounts in summary.dated_amounts.items()
        },
        "unbalanced": [s for s in ledger.statements_for(month) if s.is_balanced is False],
        "history": [(m, h) for m, h in zip(months, history) if h],
    }
    if len(context["history"]) > 1:
        context.update(_history_charts(months, history, currency))
    return context


def _history_charts(
    months: List[str], history: List[Optional[MonthSummary]], currency: str
) -> Dict[str, Any]:
    labels = [short_month(m) for m in months]

    def tip(index: int, text: str) -> str:
        return f"{month_name(months[index])}\n{text}"

    def money(amount: float) -> str:
        return format_money(amount, currency, 0)

    names = {
        "Income": "income",
        "Expenses": "expenses",
        "Put aside": "put_aside",
        "Left over": "net",
    }
    series = {
        name: [getattr(h, attribute) if h else None for h in history]
        for name, attribute in names.items()
    }
    timeline = charts.lines(
        labels,
        series,
        [
            tip(
                i,
                (
                    "\n".join(f"{n}: {money(getattr(h, a))}" for n, a in names.items())
                    if h
                    else "No data"
                ),
            )
            for i, h in enumerate(history)
        ],
        "Income, expenses, money put aside and money left over by month",
    )

    rates = [h.savings_rate if h and h.income > 0 else None for h in history]
    known = [r for r in rates if r is not None]
    rate_chart = None
    if known:
        average = sum(known) / len(known)
        rate_chart = charts.lines(
            labels,
            {"Savings rate": rates},
            [
                tip(i, f"Savings rate: {r:.1f}%" if r is not None else "No income")
                for i, r in enumerate(rates)
            ],
            "Share of income left over by month",
            unit="%",
            references=[
                (20, "Excellent 20%"),
                (10, "Good 10%"),
                (average, f"Average {average:.0f}%"),
            ],
        )

    totals: Dict[str, float] = {}
    by_month: List[Dict[str, float]] = []
    for h in history:
        amounts = {g.name: g.amount for g in h.groups} if h else {}
        by_month.append(amounts)
        for name, amount in amounts.items():
            totals[name] = totals.get(name, 0.0) + amount
    category_charts = []
    covered = sum(1 for h in history if h)
    for name in sorted(totals, key=lambda n: -totals[n])[:MAX_CATEGORY_CHARTS]:
        values = [by_month[i].get(name, 0.0) if h else None for i, h in enumerate(history)]
        tips = [tip(i, money(v) if v is not None else "No data") for i, v in enumerate(values)]
        category_charts.append(
            {
                "name": name,
                "total": totals[name],
                "average": totals[name] / covered,
                "chart": charts.columns(labels, values, tips, f"{name} by month"),
            }
        )
    return {
        "timeline": timeline,
        "timeline_names": list(names),
        "rate_chart": rate_chart,
        "category_charts": category_charts,
    }


def render_html(context: Dict[str, Any]) -> str:
    return ENVIRONMENT.get_template("report.html").render(**context)


def render_markdown(context: Dict[str, Any]) -> str:
    return ENVIRONMENT.get_template("transactions.md").render(**context)


def render_email(context: Dict[str, Any]) -> str:
    return ENVIRONMENT.get_template("email.html").render(**context)
