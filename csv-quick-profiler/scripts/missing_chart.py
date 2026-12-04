#!/usr/bin/env python3
"""
missing_chart.py - missingno-style missing-values chart, standard library only.

Writes an SVG (plain text vector graphics) that opens in any browser and can
be shown directly by Claude. No pandas, matplotlib or missingno needed.

Usage:
    python missing_chart.py data.csv                    # matrix -> data_missing_matrix.svg
    python missing_chart.py data.csv --kind bar         # completeness bar chart
    python missing_chart.py data.csv --out chart.svg    # choose the output path

The matrix chart also highlights, using the same rules as profile_csv.py so the
chart and the text report always agree:
    blue - every row that is an exact duplicate of another row (all copies)
    red  - individual cells that are outliers (Tukey IQR rule) in numeric columns
    white - missing cells
"""

import argparse
import csv
import os
import sys
from collections import Counter
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from profile_csv import (infer_type, iqr_outliers, is_missing, sniff_dialect,  # noqa: E402
                         to_number)

# Colours and sizes chosen to resemble missingno's default look.
FILLED = "#404040"
EMPTY = "#ffffff"
DUPLICATE = "#1f6fe0"
OUTLIER = "#e02020"
TEXT = "#222222"
FONT = "font-family='Helvetica, Arial, sans-serif'"


def load_data(path):
    """Return (header, mask, dup, outlier).

    mask[r][c]    True when the cell is missing
    dup[r]        True when row r is identical to at least one other row
    outlier[r][c] True when the cell is a numeric outlier in its column
    """
    dialect = sniff_dialect(path)
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        reader = csv.reader(f, dialect)
        header = next(reader, None)
        if header is None:
            return [], [], [], []
        rows = list(reader)
    n = len(header)
    names = [h.strip() or f"(unnamed_{i})" for i, h in enumerate(header)]
    mask = [[is_missing(r[i]) if i < len(r) else True for i in range(n)] for r in rows]

    counts = Counter(tuple(r) for r in rows)
    dup = [counts[tuple(r)] > 1 for r in rows]

    outlier = [[False] * n for _ in rows]
    for c in range(n):
        present = [r[c] for r in rows if c < len(r) and not is_missing(r[c])]
        if infer_type(present) not in ("integer", "float"):
            continue
        nums = [x for x in map(to_number, present) if x is not None]
        _, lo, hi = iqr_outliers(nums)
        if lo is None:
            continue
        for i, r in enumerate(rows):
            if c < len(r) and not is_missing(r[c]):
                x = to_number(r[c])
                if x is not None and (x < lo or x > hi):
                    outlier[i][c] = True
    return names, mask, dup, outlier


def svg_doc(width, height, body, title):
    return (f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' "
            f"viewBox='0 0 {width} {height}'>\n"
            f"<rect width='100%' height='100%' fill='white'/>\n"
            f"<text x='{width / 2}' y='28' text-anchor='middle' font-size='18' "
            f"fill='{TEXT}' {FONT}>{escape(title)}</text>\n"
            + "\n".join(body) + "\n</svg>\n")


def column_labels(header, x0, col_w, y):
    """Column names rotated 45 degrees above the chart, like missingno."""
    out = []
    for i, name in enumerate(header):
        cx = x0 + (i + 0.5) * col_w
        label = name if len(name) <= 24 else name[:23] + "…"
        out.append(f"<text x='{cx:.1f}' y='{y}' font-size='13' fill='{TEXT}' {FONT} "
                   f"transform='rotate(-45 {cx:.1f} {y})'>{escape(label)}</text>")
    return out


def runs(flags):
    """Group consecutive True flags so we draw one rectangle per run, not per cell."""
    out, start = [], None
    for r, flag in enumerate(flags):
        if flag and start is None:
            start = r
        elif not flag and start is not None:
            out.append((start, r))
            start = None
    if start is not None:
        out.append((start, len(flags)))
    return out


def paint(body, flags, x, w, top, plot_h, color):
    """Draw `flags` (one bool per data row) as coloured bars in a column strip.

    Small files get exact bars. Files with more rows than pixels are grouped into
    pixel-high bins shaded by the share of flagged rows, so a lone flagged row
    still shows (faintly) and is never averaged away.
    """
    n_rows = len(flags)
    if n_rows <= plot_h:
        row_h = plot_h / n_rows
        for start, end in runs(flags):
            body.append(f"<rect x='{x:.1f}' y='{top + start * row_h:.2f}' width='{w:.1f}' "
                        f"height='{(end - start) * row_h:.2f}' fill='{color}'/>")
        return
    bins = int(plot_h)
    per = n_rows / bins
    row_h = plot_h / bins
    for b in range(bins):
        chunk = flags[int(b * per):int((b + 1) * per)]
        frac = sum(chunk) / len(chunk)
        if frac:
            body.append(f"<rect x='{x:.1f}' y='{top + b * row_h:.2f}' width='{w:.1f}' "
                        f"height='{row_h:.2f}' fill='{color}' fill-opacity='{frac ** 0.5:.3f}'/>")


def matrix_chart(header, mask, title, dup=None, outlier=None):
    n_rows, n_cols = len(mask), len(header)
    col_w = max(30, min(80, 700 / n_cols))
    left, top, plot_h, spark_w = 60, 150, 420, 90
    plot_w = col_w * n_cols
    width, height = left + plot_w + spark_w + 40, top + plot_h + 70
    body = column_labels(header, left, col_w, top - 10)
    body.append(f"<rect x='{left}' y='{top}' width='{plot_w:.1f}' height='{plot_h}' fill='{FILLED}'/>")

    # Duplicate rows: a blue band across every column (drawn first so white
    # missing-value gaps and red outlier cells stay visible on top of it).
    if dup and any(dup):
        paint(body, dup, left, plot_w, top, plot_h, DUPLICATE)

    if n_rows <= plot_h:
        # Small file: one white bar per run of missing rows, exactly like missingno.
        row_h = plot_h / n_rows
        for c in range(n_cols):
            x = left + c * col_w
            for start, end in runs([row[c] for row in mask]):
                body.append(f"<rect x='{x:.1f}' y='{top + start * row_h:.2f}' width='{col_w:.1f}' "
                            f"height='{(end - start) * row_h:.2f}' fill='{EMPTY}'/>")
    else:
        # Big file: more rows than pixels, so group rows into pixel-high bins and
        # shade each bin by the share of its rows that are missing. A bin with one
        # gap shows as a faint line (never hidden); a fully empty bin is solid white.
        # Marking a bin white for ANY gap would make a 5%-missing column look empty.
        bins = int(plot_h)
        per = n_rows / bins
        row_h = plot_h / bins
        for c in range(n_cols):
            x = left + c * col_w
            for b in range(bins):
                chunk = mask[int(b * per):int((b + 1) * per)]
                frac = sum(r[c] for r in chunk) / len(chunk)
                if frac:
                    body.append(f"<rect x='{x:.1f}' y='{top + b * row_h:.2f}' width='{col_w:.1f}' "
                                f"height='{row_h:.2f}' fill='{EMPTY}' "
                                f"fill-opacity='{frac ** 0.5:.3f}'/>")
    # Outlier cells: red, drawn above everything else in the column.
    if outlier:
        for c in range(n_cols):
            flags = [row[c] for row in outlier]
            if any(flags):
                paint(body, flags, left + c * col_w, col_w, top, plot_h, OUTLIER)

    # sqrt shading: a lone gap in ~500 rows shows faintly, 5% missing reads as a
    # light tint, 100% missing is solid white. Linear shading hides small gaps.

    for c in range(1, n_cols):  # thin white separators between columns
        x = left + c * col_w
        body.append(f"<line x1='{x:.1f}' y1='{top}' x2='{x:.1f}' y2='{top + plot_h}' "
                        f"stroke='white' stroke-width='1.5'/>")

    # Row numbers on the left axis.
    body.append(f"<text x='{left - 8}' y='{top + 12}' text-anchor='end' font-size='13' {FONT}>1</text>")
    body.append(f"<text x='{left - 8}' y='{top + plot_h}' text-anchor='end' font-size='13' {FONT}>{n_rows:,}</text>")

    # Sparkline: how many columns are filled in each row (binned for big files).
    sx0, sx1 = left + plot_w + 15, left + plot_w + spark_w - 25
    filled = [n_cols - sum(row) for row in mask]
    bins = min(n_rows, int(plot_h))
    per = n_rows / bins
    lo, hi = min(filled), max(filled)
    pts = []
    for b in range(bins):
        chunk = filled[int(b * per): max(int((b + 1) * per), int(b * per) + 1)]
        v = min(chunk)  # show the worst row in each bin so gaps aren't averaged away
        x = sx0 + (v - lo) / (hi - lo or 1) * (sx1 - sx0)
        pts.append(f"{x:.1f},{top + (b + 0.5) * plot_h / bins:.1f}")
    body.append(f"<polyline points='{' '.join(pts)}' fill='none' stroke='{FILLED}' stroke-width='1.3'/>")
    body.append(f"<text x='{sx0}' y='{top + plot_h + 18}' text-anchor='middle' font-size='12' {FONT}>{lo}</text>")
    body.append(f"<text x='{sx1}' y='{top + plot_h + 18}' text-anchor='middle' font-size='12' {FONT}>{hi}</text>")

    # Legend.
    ly = top + plot_h + 45
    n_dup = sum(dup) if dup else 0
    n_out = sum(map(sum, outlier)) if outlier else 0
    n_miss = sum(map(sum, mask))
    for i, (color, label, edge) in enumerate([
            (DUPLICATE, f"duplicate row ({n_dup:,} rows)", None),
            (OUTLIER, f"outlier value ({n_out:,} cells)", None),
            (EMPTY, f"missing ({n_miss:,} cells)", "#999999"),
            (FILLED, "normal value", None)]):
        lx = left + i * 190
        stroke = f" stroke='{edge}'" if edge else ""
        body.append(f"<rect x='{lx}' y='{ly - 11}' width='14' height='14' fill='{color}'{stroke}/>")
        body.append(f"<text x='{lx + 20}' y='{ly}' font-size='12' fill='{TEXT}' {FONT}>{label}</text>")
    return svg_doc(width, height, body, title)


def bar_chart(header, mask, title):
    n_rows, n_cols = len(mask), len(header)
    col_w = max(30, min(80, 700 / n_cols))
    left, top, plot_h = 70, 170, 380
    width, height = left + col_w * n_cols + 40, top + plot_h + 30
    body = column_labels(header, left, col_w, top - 30)

    # Y axis with 0-100% gridlines.
    for pct in (0, 25, 50, 75, 100):
        y = top + plot_h * (1 - pct / 100)
        body.append(f"<line x1='{left}' y1='{y:.1f}' x2='{left + col_w * n_cols:.1f}' y2='{y:.1f}' "
                    f"stroke='#dddddd'/>")
        body.append(f"<text x='{left - 8}' y='{y + 4:.1f}' text-anchor='end' font-size='12' {FONT}>{pct}%</text>")

    for c in range(n_cols):
        present = n_rows - sum(row[c] for row in mask)
        frac = present / n_rows
        x, h = left + c * col_w + col_w * 0.12, plot_h * frac
        body.append(f"<rect x='{x:.1f}' y='{top + plot_h - h:.1f}' width='{col_w * 0.76:.1f}' "
                    f"height='{h:.1f}' fill='{FILLED}'/>")
        body.append(f"<text x='{left + (c + 0.5) * col_w:.1f}' y='{top + plot_h - h - 6:.1f}' "
                    f"text-anchor='middle' font-size='11' {FONT}>{present:,}</text>")
    return svg_doc(width, height, body, title)


def main():
    ap = argparse.ArgumentParser(description="missingno-style chart as SVG, no libraries needed.")
    ap.add_argument("path")
    ap.add_argument("--kind", choices=["matrix", "bar"], default="matrix")
    ap.add_argument("--out", help="Output SVG path (default: <file>_missing_<kind>.svg)")
    args = ap.parse_args()

    header, mask, dup, outlier = load_data(args.path)
    if not mask:
        sys.exit("No data rows to chart.")
    total = sum(map(sum, mask))
    n_dup, n_out = sum(dup), sum(map(sum, outlier))
    if args.kind == "bar":
        n_dup = n_out = 0  # the bar chart only shows completeness
    if total == 0 and n_dup == 0 and n_out == 0:
        print("No missing values, duplicate rows or outliers found, so there's nothing to chart.")
        return

    title = (f"{os.path.basename(args.path)}: {total:,} missing cells, {n_dup:,} duplicate rows, "
             f"{n_out:,} outliers ({len(mask):,} rows)") if args.kind == "matrix" else \
            f"Missing values: {os.path.basename(args.path)} ({total:,} missing cells, {len(mask):,} rows)"
    svg = (matrix_chart(header, mask, title, dup, outlier) if args.kind == "matrix"
           else bar_chart(header, mask, title))

    name = os.path.splitext(os.path.basename(args.path))[0]
    out = args.out or f"{name}_missing_{args.kind}.svg"
    with open(out, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
