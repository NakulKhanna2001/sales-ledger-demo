"""Render a portable report with native disclosure controls and CSV row anchors."""

from html import escape
from pathlib import Path

from ledger import Row


def decimal_amount(paise: int) -> str:
    whole, fraction = divmod(abs(paise), 100)
    return f"{'-' if paise < 0 else ''}{whole}.{fraction:02d}"


def money(paise: int) -> str:
    whole, fraction = divmod(abs(paise), 100)
    digits = str(whole)
    groups = [digits[-3:]]
    rest = digits[:-3]
    while rest:
        groups.append(rest[-2:])
        rest = rest[:-2]
    return f"{'−' if paise < 0 else ''}₹{','.join(reversed(groups))}.{fraction:02d}"


def metric(key: str, label: str, amount: int, rows: list) -> str:
    links = " ".join(f'<a href="#row-{r.line}">Row {r.line}</a>' for r in rows)
    basis = (f'<details><summary>Trace {len(rows)} source {"row" if len(rows) == 1 else "rows"}</summary>'
             f'<div class="row-links">{links}</div></details>') if rows else '<small>No contributing rows</small>'
    return (f'<section id="metric-{key}" class="metric" aria-labelledby="label-{key}">'
            f'<h2 id="label-{key}">{label}</h2><data id="{key}" value="{decimal_amount(amount)}">'
            f'{money(amount)}</data>{basis}</section>')


def source_row(row: Row) -> str:
    e = row.event
    status = (f'Duplicate of <a href="#row-{row.duplicate_of}">row {row.duplicate_of}</a>'
              if row.duplicate_of is not None else "Counted")
    signed = e.paise if e.kind == "sale" else -e.paise
    css_class = "duplicate" if row.duplicate_of is not None else e.kind
    return (f'<tr id="row-{row.line}" class="{css_class}"><th scope="row">{row.line}</th>'
            f'<td>{e.day.isoformat()}</td><td>{escape(e.event_id)}</td><td>{escape(e.order_id)}</td>'
            f'<td>{e.kind.capitalize()}</td><td class="amount">{money(signed)}</td><td>{status}</td></tr>')


def render(rows: list, filename: str) -> str:
    counted = [r for r in rows if r.duplicate_of is None]
    sales = [r for r in counted if r.event.kind == "sale"]
    refunds = [r for r in counted if r.event.kind == "refund"]
    gross = sum(r.event.paise for r in sales)
    returned = sum(r.event.paise for r in refunds)
    metrics = (metric("net", "Net revenue", gross - returned, counted)
               + metric("gross", "Gross sales", gross, sales)
               + metric("refunds", "Refunds", returned, refunds))
    date_span = "Empty snapshot"
    if counted:
        days = [r.event.day for r in counted]
        date_span = f'{min(days):%d %b %Y} – {max(days):%d %b %Y}'
    duplicate_count = len(rows) - len(counted)
    audit = "\n".join(source_row(row) for row in rows)
    if not audit:
        audit = '<tr><td colspan="7">No events in this snapshot.</td></tr>'
    css = Path(__file__).with_name("report.css").read_text(encoding="utf-8")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sales Ledger · {escape(filename)}</title><link rel="icon" href="data:,"><style>{css}</style></head>
<body><main>
<header><span class="brand">Sales Ledger</span><span class="period">{date_span}</span></header>
<h1>Sales reconciliation</h1>
<p class="source">Source <code>{escape(filename)}</code><span aria-hidden="true"> · </span>Indian rupees (INR)</p>
<div class="metrics">{metrics}</div>
<section aria-labelledby="source-heading"><div class="ledger-head">
<h2 id="source-heading">Source ledger</h2>
<p>{len(counted)} counted &middot; {duplicate_count} {"duplicate" if duplicate_count == 1 else "duplicates"} excluded</p></div>
<div class="scroll" tabindex="0" role="region" aria-label="Sales source rows">
<table><thead><tr><th scope="col">CSV row</th><th scope="col">Date</th><th scope="col">Event</th>
<th scope="col">Order</th><th scope="col">Type</th><th scope="col" class="amount">Signed amount</th>
<th scope="col">Treatment</th></tr></thead><tbody>{audit}</tbody></table></div></section>
<footer>Net revenue = counted sales − counted refunds. Source rows include the CSV header as row 1.</footer>
</main></body></html>
"""
