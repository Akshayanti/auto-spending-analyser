"""Charts drawn as SVG, so reports are one small file that works offline."""

import math
from typing import List, Mapping, Optional, Sequence, Tuple

from markupsafe import Markup, escape

Values = Sequence[Optional[float]]


def _nice_ticks(low: float, high: float, count: int = 4) -> List[float]:
    span = (high - low) or 1.0
    rough = span / count
    power = 10 ** math.floor(math.log10(rough))
    step = next(power * m for m in (1, 2, 2.5, 5, 10) if power * m >= rough)
    first = math.floor(low / step)
    ticks = [first * step]
    while ticks[-1] < high - step * 1e-9:
        ticks.append(ticks[-1] + step)
    return ticks


def _compact(value: float, unit: str = "") -> str:
    if unit:
        return f"{value:,.0f}{unit}"
    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:,.1f}M"
    if abs(value) >= 10_000:
        return f"{value / 1_000:,.0f}K"
    return f"{value:,.0f}"


def lines(
    labels: List[str],
    series: Mapping[str, Values],
    tips: List[str],
    title: str,
    unit: str = "",
    references: Sequence[Tuple[float, str]] = (),
) -> Markup:
    """Lines over time with a tooltip per month.

    Args:
        labels: One label per month
        series: {name: one value per month, None where there is no data}
        tips: Tooltip text per month
        title: Description for screen readers
        unit: Suffix for the axis, such as "%"
        references: Horizontal guides as (value, name)
    """
    width, height = 860, 320
    left, right, top, bottom = 56, 130 if references else 16, 14, 34
    numbers = [v for values in series.values() for v in values if v is not None]
    numbers += [value for value, _ in references]
    ticks = _nice_ticks(min(0, *numbers, 0), max(0, *numbers, 0))
    low, high = ticks[0], ticks[-1]
    plot_w, plot_h = width - left - right, height - top - bottom
    slot = plot_w / max(len(labels), 1)

    def x(i: int) -> float:
        return left + slot * (i + 0.5)

    def y(value: float) -> float:
        return top + plot_h * (high - value) / ((high - low) or 1)

    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">']
    for tick in ticks:
        kind = "axis" if abs(tick) < 1e-9 else "grid"
        out.append(
            f'<line class="{kind}" x1="{left}" x2="{width - right}" y1="{y(tick):.1f}" y2="{y(tick):.1f}"/>'
            f'<text class="tick" x="{left - 8}" y="{y(tick) + 4:.1f}" text-anchor="end">{_compact(tick, unit)}</text>'
        )
    every = math.ceil(len(labels) / 12)
    for i, label in enumerate(labels):
        if (len(labels) - 1 - i) % every == 0:
            out.append(
                f'<text class="tick" x="{x(i):.1f}" y="{height - 10}" text-anchor="middle">{escape(label)}</text>'
            )

    taken: List[float] = []
    for value, name in sorted(references, reverse=True):
        position = y(value)
        # Nudge names down when two guides are nearly the same height.
        text_y = max(position + 4, taken[-1] + 15) if taken else position + 4
        taken.append(text_y)
        out.append(
            f'<line class="reference" x1="{left}" x2="{width - right}" y1="{position:.1f}" y2="{position:.1f}"/>'
            f'<text class="tick" x="{width - right + 8}" y="{text_y:.1f}">{escape(name)}</text>'
        )

    for number, points in enumerate(series.values(), start=1):
        path, pen_down = [], False
        for i, point in enumerate(points):
            if point is None:
                pen_down = False
                continue
            path.append(f"{'L' if pen_down else 'M'}{x(i):.1f},{y(point):.1f}")
            pen_down = True
        out.append(f'<path class="line s{number}" d="{" ".join(path)}"/>')
        out += [
            f'<circle class="dot s{number}" cx="{x(i):.1f}" cy="{y(v):.1f}" r="4"/>'
            for i, v in enumerate(points)
            if v is not None
        ]
    for i, tip in enumerate(tips):
        out.append(
            f'<rect class="hover" x="{left + slot * i:.1f}" y="{top}" width="{slot:.1f}" height="{plot_h}" '
            f'tabindex="0" data-tip="{escape(tip)}"/>'
        )
    out.append("</svg>")
    return Markup("".join(out))


def columns(labels: List[str], values: Values, tips: List[str], title: str) -> Markup:
    """Small column chart of one category over time."""
    width, height, left, bottom, top = 400, 170, 44, 26, 10
    numbers = [v for v in values if v is not None]
    ticks = _nice_ticks(min([0, *numbers]), max([0, *numbers]), 3)
    low, high = ticks[0], ticks[-1]
    plot_h = height - top - bottom
    slot = (width - left - 6) / max(len(labels), 1)
    bar = min(24.0, slot * 0.66)

    def y(value: float) -> float:
        return top + plot_h * (high - value) / ((high - low) or 1)

    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">']
    for tick in ticks:
        kind = "axis" if abs(tick) < 1e-9 else "grid"
        out.append(
            f'<line class="{kind}" x1="{left}" x2="{width - 6}" y1="{y(tick):.1f}" y2="{y(tick):.1f}"/>'
            f'<text class="tick" x="{left - 6}" y="{y(tick) + 4:.1f}" text-anchor="end">{_compact(tick)}</text>'
        )
    every = math.ceil(len(labels) / 6)
    for i, label in enumerate(labels):
        centre = left + slot * (i + 0.5)
        amount = values[i]
        if (len(labels) - 1 - i) % every == 0:
            out.append(
                f'<text class="tick" x="{centre:.1f}" y="{height - 8}" text-anchor="middle">{escape(label)}</text>'
            )
        if amount:
            base, end = y(0), y(amount)
            x0, x1 = centre - bar / 2, centre + bar / 2
            r = min(4.0, abs(base - end), bar / 2)
            d = r if amount > 0 else -r
            out.append(
                f'<path class="bar" d="M{x0:.1f},{base:.1f}V{end + d:.1f}Q{x0:.1f},{end:.1f} {x0 + r:.1f},{end:.1f}'
                f'H{x1 - r:.1f}Q{x1:.1f},{end:.1f} {x1:.1f},{end + d:.1f}V{base:.1f}Z"/>'
            )
        out.append(
            f'<rect class="hover" x="{left + slot * i:.1f}" y="{top}" width="{slot:.1f}" height="{plot_h}" '
            f'tabindex="0" data-tip="{escape(tips[i])}"/>'
        )
    out.append("</svg>")
    return Markup("".join(out))
