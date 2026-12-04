#!/usr/bin/env python3
"""
missing_chart.py - missingno-style missing-values chart, standard library only.

Writes an SVG (plain text vector graphics) that opens in any browser and can
be shown directly by Claude. No pandas, matplotlib or missingno needed.

Usage:
    python missing_chart.py data.csv                    # matrix -> data_missing_matrix.svg
    python missing_chart.py data.csv --kind bar         # completeness bar chart
    python missing_chart.py data.csv --out chart.svg    # choose the output path

Missing values use the same rule as profile_csv.py, so the chart and the
text report always agree.
"""

import argparse
import csv
import os
import sys
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from profile_csv import is_missing, sniff_dialect  # noqa: E402

# Colours and sizes chosen to resemble missingno's default look.
FILLED = "#404040"
EMPTY = "#ffffff"
TEXT = "#222222"
FONT = "font-family='Helvetica, Arial, sans-serif'"


def load_mask(path):
    """Return (header, mask) where mask[row][col] is True when the cell is missing."""
    dialect = sniff_dialect(path)
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        reader = csv.reader(f, dialect)
        header = next(reader, None)
        if header is None:
            return [], []
        n = len(header)
        mask = [[is_missing(row[i]) if i < len(row) else True for i in range(n)]
                for row in reader]
    return [h.strip() or f"(unnamed_{i})" for i, h in enumerate(header)], mask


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


def missing_runs(mask, col):
    """Group consecutive missing rows so we draw one rectangle per run, not per cell."""
    runs, start = [], None
    for r, row in enumerate(mask):
        if row[col] and start is None:
            start = r
        elif not row[col] and start is not None:
            runs.append((start, r))
            start = None
    if start is not None:
        runs.append((start, len(mask)))
    return runs


def matrix_chart(header, mask, title):
    n_rows, n_cols = len(mask), len(header)
    col_w = max(30, min(80, 700 / n_cols))
    left, top, plot_h, spark_w = 60, 150, 420, 90
    plot_w = col_w * n_cols
    width, height = left + plot_w + spark_w + 40, top + plot_h + 30
    body = column_labels(header, left, col_w, top - 10)
    body.append(f"<rect x='{left}' y='{top}' width='{plot_w:.1f}' height='{plot_h}' fill='{FILLED}'/>")

    if n_rows <= plot_h:
        # Small file: one white bar per run of missing rows, exactly like missingno.
        row_h = plot_h / n_rows
        for c in range(n_cols):
            x = left + c * col_w
            for start, end in missing_runs(mask, c):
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

    header, mask = load_mask(args.path)
    if not mask:
        sys.exit("No data rows to chart.")
    total = sum(map(sum, mask))
    if total == 0:
        print("No missing values found, so there's nothing to chart.")
        return

    title = f"Missing values: {os.path.basename(args.path)} ({total:,} missing cells, {len(mask):,} rows)"
    svg = (matrix_chart if args.kind == "matrix" else bar_chart)(header, mask, title)

    name = os.path.splitext(os.path.basename(args.path))[0]
    out = args.out or f"{name}_missing_{args.kind}.svg"
    with open(out, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
