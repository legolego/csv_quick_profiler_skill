---
name: csv-quick-profiler
description: Profile a CSV file and explain its data quality in plain English — row and column counts, column types, missing values, duplicates, outliers, and messy values. Use this whenever the user shares or points to a CSV/TSV and wants to understand it, check it, clean it, or "see what's in it", even if they don't say "profile" (e.g. "can you look at this export", "is this data any good", "what columns are in here").
---

# CSV Quick Profiler

Give the user a fast, trustworthy first look at a CSV file. The script does the
counting and arithmetic, and you interpret the results. Language models are
unreliable at counting rows or computing medians over thousands of values, and
a script gets them right every time, so don't estimate these numbers by reading
the file yourself.

## Steps

1. **Run the profiler** on the file:

   ```bash
   python scripts/profile_csv.py <path-to-file.csv>
   ```

   Add `--json` if you need exact values for follow-up analysis. The default
   Markdown output is meant to be read. The script uses only the standard
   library, so nothing needs installing. It detects the delimiter
   (comma, semicolon, tab, pipe) automatically.

2. **Read the report** and decide what actually matters. The script flags
   everything mechanically, but not every flag is a problem. For example, a
   column flagged as "likely an ID" is usually fine, while a numeric column with
   non-numeric values almost always needs cleaning.

3. **Write the summary for the user** in this shape:

   - **One-sentence overview**: what the data appears to be, plus its size
     (e.g. "About 1,200 customer orders from 2024 across 9 columns.").
   - **Column table**: include the script's table as-is, or a trimmed
     version if the file has many columns.
   - **Issues worth fixing**: list the most important first. Say *why* each one
     matters and suggest a concrete fix (e.g. "`price` has 3 values like
     `N/A`. They'll break any sum, so convert them to blanks.").
   - **Looks fine**: a short line on what checked out, so the user knows
     what was verified as well as what failed.

   Keep it skimmable. The user wants to know whether they can trust the
   data and what to do next, not every statistic.

4. **Show a missing-values chart** when the report shows missing values in
   more than one column, or whenever the user asks for a chart. A picture
   makes patterns obvious that a table hides, such as blanks bunched at the
   end of the file or two columns that always go missing together.

   ```bash
   python scripts/missing_chart.py <file.csv> --out <outputs-folder>/missing_matrix.svg
   ```

   This draws a missingno-style chart as an SVG using only the standard
   library, so there's nothing to install. Use `--kind matrix` (the default)
   to show where in the file the gaps are, or `--kind bar` to show how complete
   each column is. The matrix also highlights **duplicate rows in blue** (every
   copy, across the full row) and **outlier values in red** (individual cells in
   numeric columns), with a legend and counts, so mention them in your sentence.
   On large files, each pixel row covers many data rows: a
   faint line means a few gaps and solid white means everything in that range
   is missing. Save the SVG where the user can see it, display it in your
   reply, and add one sentence on what the pattern means.

5. **Offer a next step** that fits what you found, such as a cleaning
   script, a chart of a key column, or a deeper look at one issue.

## Edge cases

- **Very large files** (hundreds of MB): the script loads rows into memory.
  Warn the user it may be slow. If needed, profile a sample made with
  `head -n 100001 big.csv > sample.csv` and say that you did.
- **Excel files** (.xlsx): this skill is for CSV. Convert first, or use a
  spreadsheet tool.
- **Empty file or header only**: the script reports this. Tell the user
  plainly rather than producing an empty report.
- **Type guesses**: a column counts as numeric if at least 95% of its
  values parse as numbers. The stray values are listed under "non-numeric
  values", so mention them instead of trusting the type silently.
