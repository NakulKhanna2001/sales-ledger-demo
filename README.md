# Sales Ledger

Turn an INR sales export into a single HTML reconciliation report. Expand a revenue total to jump to the exact CSV rows that contributed to it. Repeated events stay visible in the ledger with a link to the first occurrence.

![Sales report showing net revenue and linked source rows](docs/report-preview.png)

## Run the demo

From the checkout, use Python 3.9 or newer. No packages or accounts are required.

```sh
python3 sales_ledger.py
```

Open `sales-report.html` in your browser. The sample has four sales totaling ₹20,000.00 and two refunds totaling ₹2,000.00. Net revenue is **₹18,000.00**. CSV row 4 repeats the ₹3,200 sale from row 3 and is excluded from all three totals. The report works offline and embeds all its styling.

Run the command again for an identical file. Then replace the snapshot with a corrected export:

```sh
python3 sales_ledger.py examples/sales-corrected.csv -o sales-report.html
```

Row 5 now values order `ORDER-103` at ₹5,100 instead of ₹4,800. The report should show **₹18,300.00** net and ₹20,300.00 gross. The two snapshots are independent; each run replaces the previous HTML after the entire input passes validation.

## Bring your own export

```sh
python3 sales_ledger.py path/to/orders.csv -o path/to/report.html
```

The output's parent directory must exist. Input is UTF-8 CSV. A UTF-8 BOM, reordered columns and blank lines are supported. Keep each record on one physical line so its row link matches the original file. Supply exactly these five columns. Column names are case-sensitive.

| Column | What to supply |
| --- | --- |
| `event_id` | A stable ID for one sale or refund. Matching repeats are counted once. |
| `order_id` | The order the sale or refund belongs to. Include one sale per order. |
| `date` | Calendar date in `YYYY-MM-DD` format. |
| `kind` | `sale` or `refund`. |
| `amount` | A positive INR amount with up to 15 whole digits and up to two decimal places, such as `1200.50`. Enter refunds as positive values. |

IDs are case-sensitive, surrounding field whitespace is trimmed, and amounts use integer paise. Repeated IDs must agree on every field after normalization. A refund may appear before its sale in the file, but its date must be on or after the sale. Partial refunds are supported; total refunds for an order cannot exceed the sale. A conflicting event, unmatched refund or malformed value stops the import and preserves the last report.

Use a complete order-level snapshot containing the underlying sales for all refunds. Aggregate line items into sales before importing. The report contains the source event and order IDs you provide; use synthetic IDs for public demos.

## Run the tests

```sh
python3 -m unittest discover -s tests -v
```
