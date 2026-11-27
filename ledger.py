"""Parse, deduplicate and reconcile a full snapshot of INR sales events."""

import csv
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Optional


COLUMNS = ("event_id", "order_id", "date", "kind", "amount")


@dataclass(frozen=True)
class Event:
    event_id: str
    order_id: str
    day: date
    kind: str
    paise: int


@dataclass(frozen=True)
class Row:
    line: int
    event: Event
    duplicate_of: Optional[int]


def parse_event(fields: dict, line: int) -> Event:
    for key in ("event_id", "order_id"):
        if not fields[key] or not fields[key].isprintable():
            raise ValueError(f"row {line}: {key} must be nonempty printable text")
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", fields["date"]):
            raise ValueError
        day = date.fromisoformat(fields["date"])
    except ValueError:
        raise ValueError(f"row {line}: date must be a valid YYYY-MM-DD") from None
    if fields["kind"] not in ("sale", "refund"):
        raise ValueError(f"row {line}: kind must be sale or refund")
    amount = fields["amount"]
    if not re.fullmatch(r"[0-9]{1,15}(\.[0-9]{1,2})?", amount):
        raise ValueError(f"row {line}: amount must be a positive INR value with up to 15 digits and two decimal places")
    whole, _, fraction = amount.partition(".")
    paise = int(whole) * 100 + int(fraction.ljust(2, "0"))
    if paise == 0:
        raise ValueError(f"row {line}: amount must be positive")
    return Event(fields["event_id"], fields["order_id"], day, fields["kind"], paise)


def reconcile_orders(rows: list) -> None:
    sales = {}
    for row in rows:
        event = row.event
        if row.duplicate_of is None and event.kind == "sale":
            if event.order_id in sales:
                raise ValueError(f"row {row.line}: second sale for {event.order_id!r}; first sale on row {sales[event.order_id].line}")
            sales[event.order_id] = row
    refunded = {}
    for row in rows:
        event = row.event
        if row.duplicate_of is not None or event.kind != "refund":
            continue
        if event.order_id not in sales:
            raise ValueError(f"row {row.line}: refund for unknown order {event.order_id!r}")
        sale = sales[event.order_id]
        if event.day < sale.event.day:
            raise ValueError(f"row {row.line}: refund dated before its sale on row {sale.line}")
        refunded[event.order_id] = refunded.get(event.order_id, 0) + event.paise
        if refunded[event.order_id] > sale.event.paise:
            raise ValueError(f"row {row.line}: refunds exceed the sale on row {sale.line}")


def read_snapshot(path: Path) -> list:
    rows = []
    seen = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            header = next(reader, [])
            if sorted(header) != sorted(COLUMNS):
                raise ValueError(f"CSV header must contain each of: {', '.join(COLUMNS)}")
            previous_line = reader.line_num
            for record in reader:
                start = previous_line + 1
                line = reader.line_num
                previous_line = line
                if start != line:
                    raise ValueError(f"row {start}: keep each CSV record on one physical line")
                if not record:
                    continue
                if len(record) != len(COLUMNS):
                    raise ValueError(f"row {line}: expected 5 columns, found {len(record)}")
                event = parse_event(dict(zip(header, (value.strip() for value in record))), line)
                first = seen.get(event.event_id)
                if first is not None and first.event != event:
                    raise ValueError(f"row {line}: conflicting event {event.event_id!r}; compare with row {first.line}")
                row = Row(line, event, first.line if first is not None else None)
                if first is None:
                    seen[event.event_id] = row
                rows.append(row)
        except csv.Error as error:
            raise ValueError(f"row {reader.line_num}: invalid CSV: {error}") from None
    reconcile_orders(rows)
    return rows
