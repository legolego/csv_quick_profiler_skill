#!/usr/bin/env python3
"""
profile_csv.py - Quick, dependency-free profile of a CSV file.

Usage:
    python profile_csv.py data.csv            # Markdown report
    python profile_csv.py data.csv --json     # Machine-readable JSON

Reports, per file:   row/column counts, delimiter, duplicate rows
Reports, per column: inferred type, missing values, unique values,
                     numeric stats + outliers (IQR rule), top values

Uses only the Python standard library so it runs anywhere Python 3.8+ does.
"""

import argparse
import csv
import json
import statistics
import sys
from collections import Counter
from datetime import datetime

# Values we treat as "missing" in addition to empty strings.
MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "-", "?"}
BOOL_TOKENS = {"true", "false", "yes", "no", "t", "f", "y", "n"}
DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d",
                "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%b %d %Y", "%d-%b-%Y"]


def is_missing(value):
    return value.strip().lower() in MISSING_TOKENS


def to_number(value):
    """Parse a number, tolerating thousands separators, $ and %."""
    cleaned = value.strip().replace(",", "").replace("$", "").rstrip("%")
    try:
        return float(cleaned)
    except ValueError:
        return None


def is_date(value):
    v = value.strip()
    for fmt in DATE_FORMATS:
        try:
            datetime.strptime(v, fmt)
            return True
        except ValueError:
            continue
    return False


def infer_type(values):
    """Pick the narrowest type that fits at least 95% of non-missing values.

    The 95% threshold lets a numeric column with a few typos still read as
    numeric; the stray values are reported separately so they aren't hidden.
    """
    if not values:
        return "empty"
    n = len(values)
    threshold = 0.95 * n
    nums = [to_number(v) for v in values]
    num_ok = sum(x is not None for x in nums)
    if num_ok >= threshold:
        ints = all(x is None or float(x).is_integer() for x in nums)
        return "integer" if ints else "float"
    if sum(v.strip().lower() in BOOL_TOKENS for v in values) >= threshold:
        return "boolean"
    if sum(is_date(v) for v in values) >= threshold:
        return "date"
    return "text"


def iqr_outliers(nums):
    """Return values outside [Q1 - 1.5*IQR, Q3 + 1.5*IQR] (Tukey's rule)."""
    if len(nums) < 4:
        return [], None, None
    q1, _, q3 = statistics.quantiles(nums, n=4)
    iqr = q3 - q1
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    return [x for x in nums if x < lo or x > hi], lo, hi


def sniff_dialect(path):
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        sample = f.read(64 * 1024)
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        return csv.excel  # fall back to plain comma-separated


def profile(path):
    dialect = sniff_dialect(path)
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        reader = csv.reader(f, dialect)
        try:
            header = next(reader)
        except StopIteration:
            return {"file": path, "rows": 0, "columns": 0, "error": "File is empty"}
        rows = list(reader)

    if not rows:
        return {"file": path, "rows": 0, "columns": len(header),
                "error": f"Header found ({', '.join(header)}) but no data rows"}

    header = [h.strip() or f"(unnamed_{i})" for i, h in enumerate(header)]
    ragged = [i + 2 for i, r in enumerate(rows) if len(r) != len(header)]  # +2: 1-based, after header
    dup_count = len(rows) - len({tuple(r) for r in rows})

    columns = []
    for idx, name in enumerate(header):
        raw = [r[idx] if idx < len(r) else "" for r in rows]
        present = [v for v in raw if not is_missing(v)]
        missing = len(raw) - len(present)
        col_type = infer_type(present)
        col = {
            "name": name,
            "type": col_type,
            "missing": missing,
            "missing_pct": round(100 * missing / len(raw), 1) if raw else 0.0,
            "unique": len(set(present)),
        }

        if col_type in ("integer", "float"):
            parsed = [(v, to_number(v)) for v in present]
            nums = [x for _, x in parsed if x is not None]
            col["non_numeric_values"] = sorted({v for v, x in parsed if x is None})[:10]
            outliers, lo, hi = iqr_outliers(nums)
            col.update({
                "min": min(nums), "max": max(nums),
                "mean": round(statistics.fmean(nums), 4),
                "median": statistics.median(nums),
                "std": round(statistics.stdev(nums), 4) if len(nums) > 1 else 0.0,
                "outlier_count": len(outliers),
                "outlier_examples": sorted(set(outliers))[:5],
                "outlier_bounds": [round(lo, 4), round(hi, 4)] if lo is not None else None,
            })
        else:
            col["top_values"] = Counter(present).most_common(5)
            if col_type == "text":
                # Same value with different case/whitespace often means dirty data.
                norm = Counter(v.strip().lower() for v in present)
                variants = [k for k in norm
                            if len({v for v in present if v.strip().lower() == k}) > 1]
                col["inconsistent_variants"] = variants[:5]

        if present and col["unique"] == len(present) == len(raw):
            col["looks_like_id"] = True
        if col["unique"] == 1:
            col["constant"] = True
        columns.append(col)

    return {
        "file": path,
        "delimiter": dialect.delimiter,
        "rows": len(rows),
        "columns": len(header),
        "duplicate_rows": dup_count,
        "ragged_rows": ragged[:20],
        "column_profiles": columns,
    }


def fmt(x):
    if isinstance(x, float):
        return f"{x:,.4g}" if abs(x) < 1e6 else f"{x:,.0f}"
    return str(x)


def to_markdown(p):
    if "error" in p:
        return f"# Profile: {p['file']}\n\n**Error:** {p['error']}\n"
    out = [f"# Profile: {p['file']}", "",
           f"- **Rows:** {p['rows']:,}  |  **Columns:** {p['columns']}  |  "
           f"**Delimiter:** `{p['delimiter']!r}`",
           f"- **Duplicate rows:** {p['duplicate_rows']}"]
    if p["ragged_rows"]:
        out.append(f"- **Rows with wrong field count** (line numbers): {p['ragged_rows']}")
    out += ["", "## Columns", "",
            "| Column | Type | Missing | Unique | Summary |",
            "|---|---|---|---|---|"]
    for c in p["column_profiles"]:
        if c["type"] in ("integer", "float"):
            summary = (f"min {fmt(c['min'])}, median {fmt(c['median'])}, "
                       f"max {fmt(c['max'])}, mean {fmt(c['mean'])}")
        elif c["type"] == "empty":
            summary = "all values missing"
        else:
            summary = ", ".join(f"{v} ({n})" for v, n in c["top_values"][:3])
        out.append(f"| {c['name']} | {c['type']} | {c['missing']} ({c['missing_pct']}%) "
                   f"| {c['unique']} | {summary} |")

    flags = []
    for c in p["column_profiles"]:
        if c.get("outlier_count"):
            flags.append(f"**{c['name']}**: {c['outlier_count']} outlier(s) outside "
                         f"{c['outlier_bounds']}, e.g. {[fmt(x) for x in c['outlier_examples']]}")
        if c.get("non_numeric_values"):
            flags.append(f"**{c['name']}**: non-numeric values in a numeric column: "
                         f"{c['non_numeric_values']}")
        if c.get("inconsistent_variants"):
            flags.append(f"**{c['name']}**: same value written differently "
                         f"(case/spacing): {c['inconsistent_variants']}")
        if c["missing_pct"] >= 20:
            flags.append(f"**{c['name']}**: {c['missing_pct']}% missing")
        if c.get("constant"):
            flags.append(f"**{c['name']}**: only one distinct value")
        if c.get("looks_like_id"):
            flags.append(f"**{c['name']}**: every value unique, likely an ID column")
    if flags:
        out += ["", "## Flags", ""] + [f"- {f}" for f in flags]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Quick profile of a CSV file.")
    ap.add_argument("path", help="Path to the CSV file")
    ap.add_argument("--json", action="store_true", help="Output JSON instead of Markdown")
    args = ap.parse_args()
    try:
        result = profile(args.path)
    except FileNotFoundError:
        sys.exit(f"File not found: {args.path}")
    print(json.dumps(result, indent=2, default=str) if args.json else to_markdown(result))


if __name__ == "__main__":
    main()
