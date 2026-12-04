"""Folder layout and file logic for the Acme Software audit file demo.

Everything lives in local folders under ``audit_file_demo/data``:

    shared_drop/  where new audit notification files arrive
    input/        working copy picked up by the process
    staging/      one month's records, waiting for the reviewer to enrich
    outbox/       final, validated and enriched file
    archive/      original file once processing is finished
"""
from __future__ import annotations

import csv
import random
import shutil
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DEMO_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = DEMO_DIR / "data"
FOLDERS = ("shared_drop", "input", "staging", "outbox", "archive")

SOURCE_COLUMNS = [
    "notice_id", "customer_id", "customer_name", "product",
    "license_count", "region", "account_manager", "audit_date",
]
REVIEW_COLUMNS = ["assigned_auditor", "audit_type"]
AUTO_COLUMNS = ["notice_due_date", "priority", "batch_id", "processed_at"]
AUDIT_TYPES = ("Remote", "Onsite")

CUSTOMERS = [
    "Northwind Traders", "Contoso Retail", "Fabrikam Logistics", "Tailspin Air",
    "Wingtip Foods", "Litware Health", "Proseware Labs", "Adventure Outfitters",
    "Blue Yonder Freight", "Coho Vineyard", "Fourth Coffee", "Margie's Travel",
    "Lucerne Publishing", "Woodgrove Financial", "Alpine Ski House", "Trey Research",
    "Graphic Design Institute", "Humongous Insurance", "Relecloud Media", "VanArsdel Foods",
]
PRODUCTS = [
    "Acme Analytics Suite", "Acme Cloud Platform", "Acme DevOps Studio",
    "Acme Data Vault", "Acme Secure Gateway",
]
REGIONS = ["NA-East", "NA-West", "EMEA", "APAC", "LATAM"]
ACCOUNT_MANAGERS = [
    "Priya Shah", "Daniel Okafor", "Mei Lin", "Lucas Moreau", "Sofia Alvarez", "Jordan Reyes",
]


def ensure_folders() -> None:
    for name in FOLDERS:
        (DATA_DIR / name).mkdir(parents=True, exist_ok=True)


def folder(name: str) -> Path:
    if name not in FOLDERS:
        raise ValueError(f"unknown folder {name!r}")
    return DATA_DIR / name


def rel(path: Path) -> str:
    """Path relative to the data folder, e.g. ``staging/acme_audit_2026-11.csv``."""
    return str(Path(path).resolve().relative_to(DATA_DIR.resolve()))


def resolve(relative: str) -> Path:
    """Turn ``staging/x.csv`` back into a path, refusing anything outside the data folder."""
    path = (DATA_DIR / relative).resolve()
    if DATA_DIR.resolve() not in path.parents:
        raise ValueError(f"path outside the data folder: {relative!r}")
    return path


def _read(path: Path) -> tuple[list[str], list[dict]]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        rows = [{k.strip(): (v or "").strip() for k, v in row.items() if k} for row in reader]
        return [c.strip() for c in (reader.fieldnames or [])], rows


def _write(path: Path, columns: list[str], rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _month_start(d: date, offset: int) -> date:
    m = d.month - 1 + offset
    return date(d.year + m // 12, m % 12 + 1, 1)


def month_label(month: str) -> str:
    return datetime.strptime(month, "%Y-%m").strftime("%B %Y")


# ---------------------------------------------------------------- new file

def generate_audit_file(today: date | None = None, seed: int | None = None) -> Path:
    """Write a fresh audit notification file into ``shared_drop/``.

    Audit dates cover the 6 months before and the 6 months after the current month,
    with 3-6 notices per month, so any run has a dozen months to choose from.
    """
    ensure_folders()
    rng = random.Random(seed)
    today = today or date.today()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    rows: list[dict] = []
    for offset in range(-6, 7):
        start = _month_start(today, offset)
        days = (_month_start(today, offset + 1) - start).days
        for _ in range(rng.randint(3, 6)):
            rows.append({
                "customer_name": rng.choice(CUSTOMERS),
                "product": rng.choice(PRODUCTS),
                "license_count": rng.choice([25, 50, 75, 120, 150, 250, 400, 600, 900, 1500]),
                "region": rng.choice(REGIONS),
                "account_manager": rng.choice(ACCOUNT_MANAGERS),
                "audit_date": (start + timedelta(days=rng.randrange(days))).isoformat(),
            })
    rng.shuffle(rows)
    for i, row in enumerate(rows, start=1):
        row["notice_id"] = f"AN-{stamp[2:8]}-{i:04d}"
        row["customer_id"] = f"CUST-{10000 + CUSTOMERS.index(row['customer_name']) * 37:05d}"
    path = folder("shared_drop") / f"acme_audit_notices_{stamp}.csv"
    _write(path, SOURCE_COLUMNS, rows)
    return path


# ---------------------------------------------------------------- process steps

def copy_to_input(source: str) -> dict:
    """Copy a file from the shared drop into ``input/``."""
    ensure_folders()
    src = resolve(source)
    dest = folder("input") / src.name
    shutil.copy2(src, dest)
    return {"file_name": src.name, "input_file": rel(dest)}


def read_audit_file(input_file: str) -> dict:
    columns, rows = _read(resolve(input_file))
    missing = [c for c in SOURCE_COLUMNS if c not in columns]
    if missing:
        raise ValueError(f"file is missing columns: {', '.join(missing)}")
    counts = Counter(r["audit_date"][:7] for r in rows if r.get("audit_date"))
    months = sorted(counts)
    return {
        "row_count": len(rows),
        "months": months,
        "month_counts": dict(counts),
        "month_options": [
            {"value": m, "label": f"{month_label(m)} ({counts[m]} records)"} for m in months
        ],
        "months_text": ", ".join(f"{m} ({counts[m]})" for m in months),
    }


def filter_by_month(input_file: str, month: str, run_id: str) -> dict:
    """Copy one month's records into a new staging file with blank review columns."""
    month = (month or "").strip()
    datetime.strptime(month, "%Y-%m")  # raises on a bad value
    _, rows = _read(resolve(input_file))
    picked = [r for r in rows if r.get("audit_date", "").startswith(month)]
    if not picked:
        raise ValueError(f"no records for {month} in {input_file}")
    picked.sort(key=lambda r: (r["audit_date"], r["notice_id"]))
    for r in picked:
        for c in REVIEW_COLUMNS:
            r[c] = ""
    path = folder("staging") / f"acme_audit_{month}_{run_id[:8]}.csv"
    _write(path, SOURCE_COLUMNS + REVIEW_COLUMNS, picked)
    return {"staging_file": rel(path), "staged_rows": len(picked), "month_label": month_label(month)}


def validate_staged_file(staging_file: str, expected_rows: int, month: str) -> dict:
    columns, rows = _read(resolve(staging_file))
    errors: list[str] = []
    for c in REVIEW_COLUMNS:
        if c not in columns:
            errors.append(f"Column '{c}' is missing.")
    if len(rows) != int(expected_rows):
        errors.append(f"File has {len(rows)} records; {expected_rows} were staged.")
    no_auditor = [r.get("notice_id", "?") for r in rows if not r.get("assigned_auditor")]
    if no_auditor:
        errors.append(f"{len(no_auditor)} record(s) have no assigned auditor: {', '.join(no_auditor[:5])}"
                      + (" …" if len(no_auditor) > 5 else ""))
    allowed = {t.lower() for t in AUDIT_TYPES}
    bad_type = [r.get("notice_id", "?") for r in rows if r.get("audit_type", "").lower() not in allowed]
    if bad_type:
        errors.append(f"{len(bad_type)} record(s) need audit type Remote or Onsite: {', '.join(bad_type[:5])}"
                      + (" …" if len(bad_type) > 5 else ""))
    dupes = [n for n, k in Counter(r.get("notice_id") for r in rows).items() if k > 1]
    if dupes:
        errors.append(f"Duplicate notice IDs: {', '.join(dupes)}")
    wrong_month = [r.get("notice_id", "?") for r in rows if not r.get("audit_date", "").startswith(month)]
    if wrong_month:
        errors.append(f"Audit date outside {month_label(month)}: {', '.join(wrong_month[:5])}")
    return {
        "valid": not errors,
        "errors": errors,
        "error_text": "\n".join(f"• {e}" for e in errors),
        "checked_rows": len(rows),
    }


def _priority(license_count: str) -> str:
    try:
        n = int(float(license_count))
    except ValueError:
        return "Medium"
    return "High" if n >= 500 else "Medium" if n >= 100 else "Low"


def enrich_to_outbox(staging_file: str, month: str, run_id: str) -> dict:
    columns, rows = _read(resolve(staging_file))
    batch_id = f"ACME-{month.replace('-', '')}-{run_id[:8].upper()}"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for r in rows:
        audit = date.fromisoformat(r["audit_date"])
        r["notice_due_date"] = (audit - timedelta(days=30)).isoformat()
        r["priority"] = _priority(r.get("license_count", ""))
        r["audit_type"] = r.get("audit_type", "").capitalize()
        r["batch_id"] = batch_id
        r["processed_at"] = now
    out_cols = [c for c in columns if c not in AUTO_COLUMNS] + AUTO_COLUMNS
    path = folder("outbox") / f"acme_audit_{month}_{batch_id}.csv"
    _write(path, out_cols, rows)
    resolve(staging_file).unlink(missing_ok=True)  # the file has moved on from staging to the outbox
    return {
        "outbox_file": rel(path),
        "batch_id": batch_id,
        "rows": len(rows),
        "priority_counts": dict(Counter(r["priority"] for r in rows)),
    }


def archive_original(input_file: str) -> dict:
    src = resolve(input_file)
    dest = folder("archive") / src.name
    if src.exists():
        shutil.move(src, dest)
    return {"archive_file": rel(dest)}


def list_folders() -> dict:
    ensure_folders()
    out = {}
    for name in FOLDERS:
        files = sorted(folder(name).glob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
        out[name] = [
            {"name": p.name, "path": rel(p), "size": p.stat().st_size,
             "modified": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")}
            for p in files
        ]
    return out
