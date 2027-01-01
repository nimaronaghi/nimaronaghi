"""Render both GitHub profile themes from a private rolling activity snapshot."""

import json
import os
import sys
from datetime import date, timedelta
from html import escape
from pathlib import Path


CLIENTS = ("Codex", "Claude Code", "Antigravity")
MONTHS = ("January", "February", "March", "April", "May", "June",
          "July", "August", "September", "October", "November", "December")
THRESHOLDS = (0, 10_000_000, 75_000_000, 200_000_000, 500_000_000)
RADII = (2.25, 3.25, 3.92, 4.43, 5.02, 5.66)
ASSETS = Path(__file__).resolve().parent / "assets"
PRIOR_WEEKS = 52


def window_start(end):
    """Match GitHub's grid of 52 prior weeks plus the current week to date."""
    days = PRIOR_WEEKS * 7 + (end.weekday() + 1) % 7
    if end.toordinal() <= days:
        raise ValueError("Reporting period starts before the calendar")
    return end - timedelta(days=days)


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate field")
    return result


def parse_date(value):
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError("Expected a calendar date")
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("Expected a calendar date")
    return day


def parse_snapshot(raw):
    doc = json.loads(raw, object_pairs_hook=unique_keys)
    if (not isinstance(doc, dict) or set(doc) != {"v", "through", "days"}
            or type(doc["v"]) is not int or doc["v"] != 1):
        raise ValueError("Invalid schema")
    end = parse_date(doc["through"])
    start = window_start(end)
    if not isinstance(doc["days"], dict) or not 1 <= len(doc["days"]) <= (end - start).days + 1:
        raise ValueError("Expected active days")
    days = {}
    for key, counts in doc["days"].items():
        day = parse_date(key)
        if not start <= day <= end:
            raise ValueError("Date outside reporting period")
        if (not isinstance(counts, list) or len(counts) != len(CLIENTS)
                or any(type(n) is not int or not 0 <= n < 2**63 for n in counts)
                or not any(counts)):
            raise ValueError("Expected three nonnegative counts with activity")
        days[day] = counts
    return end, days


def compact(n):
    """Keep small totals readable and promote rounded 1000s to the next unit."""
    if n < 1000:
        return str(n)
    for scale, suffix in enumerate("KMBTQ", 1):
        value = n / 1000**scale
        digits = 2 if suffix in "BTQ" or value < 10 else 1 if value < 100 else 0
        if round(value, digits) < 1000:
            return f"{value:.{digits}f}{suffix}"
    return f"{n:.2e}"


def render(end, days, *, dark):
    if dark:
        bg, ink, rule, muted, dim = "#0d131e", "#e4ebf5", "#253040", "#a5b2c6", "#94a5bc"
        tones = ("#2a384a", "#405b80", "#587fb2", "#83aade", "#b5d9f2", "#fff0c9")
    else:
        bg, ink, rule, muted, dim = "#fdfefe", "#142339", "#d7e0eb", "#505f74", "#627286"
        tones = ("#d9e2ee", "#b9cee4", "#8babc9", "#658cb7", "#365d8b", "#192d50")

    parts = []
    add = parts.append

    def text(x, y, label, size, color, weight=400, anchor="start", spacing=0):
        add(f'<text x="{x:.2f}" y="{y:.2f}" font-family="Segoe UI, Arial, sans-serif" '
            f'font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{anchor}" '
            f'letter-spacing="{spacing}">{escape(str(label))}</text>')

    def line(x1, y1, x2, y2, opacity=1, width=1):
        add(f'<path d="M{x1} {y1}L{x2} {y2}" fill="none" stroke="{rule}" '
            f'stroke-width="{width}" stroke-opacity="{opacity}"/>')

    def circle(x, y, radius, color, opacity=1):
        add(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius:.2f}" '
            f'fill="{color}" fill-opacity="{opacity:.3f}"/>')

    def dot(x, y, level):
        r = RADII[level]
        if level >= 3:
            circle(x, y, r * 2, f"url(#light{level})")
        circle(x, y, r, tones[level])
        if level >= 4 and dark:
            circle(x, y, r * .74, "url(#inner)", .64 if level == 5 else .3)

    start = window_start(end)
    totals = [sum(column) for column in zip(*days.values())]
    tokens = sum(totals)
    total = f"{compact(tokens)} {'token' if tokens == 1 else 'tokens'}"
    active = len(days)
    noun = "day" if active == 1 else "days"
    def date_label(day, *, short=False):
        month = MONTHS[day.month - 1]
        label = f"{month[:3]} {day.day}" if short else f"{month} {day.day:02d}"
        return f"{label}, {day.year:04d}"

    period = f"{date_label(start, short=True)} – {date_label(end, short=True)}"
    summary = ", ".join(f"{client} {compact(n)}" for client, n in zip(CLIENTS, totals))
    add('<svg xmlns="http://www.w3.org/2000/svg" width="952" height="274" '
        'viewBox="0 0 952 274" role="img" aria-labelledby="title description">')
    add(f'<title id="title">AI activity, {period}</title>')
    add(f'<desc id="description">{active} recorded active {noun} from '
        f'{date_label(start)} through {date_label(end)}. '
        f'{total} including cached input. {summary}. Each column represents one week. '
        'Larger dots show more tokens. The smallest dots indicate no recorded activity.</desc>')
    add('<defs>')
    for level in (3, 4, 5):
        color = tones[level]
        opacity = (.08, .13, .18)[level - 3] if dark else .06
        add(f'<radialGradient id="light{level}"><stop offset="0%" stop-color="{color}" stop-opacity=".6"/>'
            f'<stop offset="52%" stop-color="{color}" stop-opacity="{opacity}"/>'
            f'<stop offset="100%" stop-color="{color}" stop-opacity="0"/></radialGradient>')
    add('<radialGradient id="inner"><stop stop-color="#ffffff" offset="0"/>'
        '<stop stop-color="#ffffff" stop-opacity="0" offset="1"/></radialGradient></defs>')
    add(f'<rect x=".6" y=".6" width="950.8" height="272.8" rx="15" fill="{bg}" '
        f'stroke="{rule}" stroke-width="1.2"/>')
    text(29, 43, "AI activity", 24, ink, 600, spacing=-.45)
    line(155, 26, 155, 44, width=1.15)
    text(172, 42, period, 16, muted)
    text(923, 41, f"{total}   ·   {active} active {noun}", 17, ink, anchor="end")

    step = (917 - 81) / PRIOR_WEEKS
    for row, label in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        text(29, 99 + step * row + 4.65, label, 14, dim)
    for i in range((end - start).days + 1):
        day = start + timedelta(days=i)
        column, row = divmod(i, 7)
        x, y = 81 + step * column, 99 + step * row
        if day.day == 1:
            text(x - 5, 77, MONTHS[day.month - 1][:3], 14, dim)
        count = sum(days.get(day, ()))
        dot(x, y, sum(count > threshold for threshold in THRESHOLDS))

    line(29, 219, 923, 219, .83)
    for x, dx, name, count in zip((29, 212, 436), (56, 105, 100), CLIENTS, totals):
        text(x, 252, name, 16, muted)
        text(x + dx, 252, compact(count), 16, ink, 600)
    for x in (184, 407):
        line(x, 240, x, 253)
    text(757, 251, "Less", 14, dim, anchor="end")
    for level in range(6):
        dot(776 + level * 17.45, 246.3, level)
    text(923, 251, "More", 14, dim, anchor="end")
    add("</svg>")
    return "\n".join(parts)


def main():
    try:
        end, days = parse_snapshot(os.environ.get("AI_ACTIVITY_V1", ""))
    except (ValueError, RecursionError):
        print("Missing or invalid AI_ACTIVITY_V1 snapshot.", file=sys.stderr)
        return 1
    ASSETS.mkdir(exist_ok=True)
    for theme in ("dark", "light"):
        svg = render(end, days, dark=theme == "dark")
        (ASSETS / f"ai-activity-{theme}.svg").write_bytes(svg.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
