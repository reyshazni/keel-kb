"""Large-table run: grow the demo orders export, then recompute each table question's answer."""

import csv
import datetime as dt
import hashlib
import random
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SEED = 7
REFUND_RATE = 0.05
MAX_PARTS_QTY = 4
DAYS = 61  # 2026-10-01 to 2026-11-30, the period the questions and the card name
START = dt.date(2026, 10, 1)
# The demo's catalog: category, item, unit price in USD, relative weight in the export.
CATALOG = (
    ("bike", "City Cruiser 3", 649.0, 3),
    ("bike", "E-Commuter 500", 2199.0, 2),
    ("bike", "Gravel One", 1299.0, 3),
    ("bike", "Kids Bike 20", 289.0, 2),
    ("parts", "Bottle cage", 12.0, 2),
    ("parts", "Brake pads", 18.0, 2),
    ("parts", "Chain 11-speed", 42.0, 2),
    ("parts", "Helmet M", 65.0, 2),
    ("parts", "Inner tube 700c", 7.5, 2),
    ("parts", "Lights set", 54.0, 2),
    ("service", "Brake bleed", 45.0, 1),
    ("service", "Tune-up", 79.0, 5),
    ("service", "Wheel truing", 35.0, 2),
)


def _row(rnd: random.Random, n: int) -> list[str]:
    category, item, price, _ = rnd.choices(CATALOG, weights=[c[3] for c in CATALOG])[0]
    qty = rnd.randint(1, MAX_PARTS_QTY) if category == "parts" else 1
    day = START + dt.timedelta(days=rnd.randrange(DAYS))
    channel = "store" if category == "service" else rnd.choice(("store", "web"))
    refunded = "true" if rnd.random() < REFUND_RATE else "false"
    total = f"{qty * price:.2f}"
    return [
        f"B-{n:06d}",
        day.isoformat(),
        channel,
        category,
        item,
        str(qty),
        f"{price:.2f}",
        total,
        refunded,
    ]


def grow_orders(base: Path, rows: int) -> None:
    """Append generated orders to the base KB's export, and keep its manifest and card true."""
    path = base / "raw" / "sales" / "orders.csv"
    rnd = random.Random(SEED)
    with path.open("a", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(_row(rnd, n) for n in range(1, rows + 1))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest = base / "raw" / "MANIFEST.csv"
    lines = manifest.read_text(encoding="utf-8").splitlines()
    fixed = [_with_digest(line, digest) for line in lines]
    manifest.write_text("\n".join(fixed) + "\n", encoding="utf-8")
    card = base / "kb" / "data-dictionary" / "data-orders.md"
    total = rows + 30
    card.write_text(card.read_text(encoding="utf-8").replace("(30 rows)", f"({total} rows)"))


def _with_digest(line: str, digest: str) -> str:
    if not line.startswith("raw/sales/orders.csv,"):
        return line
    path, _, rest = line.split(",", 2)
    return f"{path},{digest},{rest}"


def answer(base: Path, sql: str) -> str:
    """Run a question's gold SQL on the base KB and write the expected answer as text."""
    cmd = [str(REPO / "bin" / "keel"), "-C", str(base), "sql", sql]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    rows = [line.split("\t") for line in out.splitlines()[1:] if line]
    if len(rows[0]) == 1:
        return _number(rows[0][0])
    top = [r for r in rows if r[1] == rows[0][1]]
    names = " and ".join(r[0] for r in top)
    return f"{names} ({_number(rows[0][1])} units{' each' if len(top) > 1 else ''})"


def _number(text: str) -> str:
    value = round(float(text), 2)
    return str(int(value)) if value.is_integer() else f"{value:.2f}"
