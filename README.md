# CSV Quick Profiler: a Claude skill

A [Claude skill](https://claude.com/docs/skills/how-to) that gives a fast, reliable first look at any CSV file. It reports row and column counts, column types, missing values, duplicates and outliers, plus messy values such as `"free"` in a price column or `"north"` next to `"North"`.

**The design idea:** the Python script does everything that has to be exact (counting, statistics, type checks), and Claude does the part that needs judgment: deciding which issues matter and explaining them in plain English. Language models are unreliable at arithmetic over thousands of rows, so the skill doesn't ask them to do it.

## Repository layout

```
csv-quick-profiler/          ← the skill itself (this folder is what you upload)
├── SKILL.md                 ← when to use the skill + instructions for Claude
├── scripts/profile_csv.py   ← standard-library-only profiler
└── scripts/missing_chart.py ← SVG chart: missing (white), duplicates (blue), outliers (red)
examples/sales_sample.csv    ← sample data with planted problems
tests/test_profile_csv.py    ← unit tests (python -m unittest discover tests)
.github/workflows/           ← CI: tests on every push, zip built on each release
```

## Try the script on its own

```bash
python csv-quick-profiler/scripts/profile_csv.py examples/sales_sample.csv
python csv-quick-profiler/scripts/profile_csv.py examples/sales_sample.csv --json
```

Requires Python 3.10 or newer. Nothing else needs installing.

## Install the skill

- **Claude app:** download `csv-quick-profiler.zip` from the latest [Release](../../releases), then upload it in **Customize > Skills**.
- **Claude Code:** copy the `csv-quick-profiler/` folder into `~/.claude/skills/`.

## Releasing a new version

1. Make the change, add a test, and note it in `CHANGELOG.md`.
2. Commit, then tag the version and push it:
   ```bash
   git tag v1.1.0 && git push origin main --tags
   ```
3. GitHub Actions runs the tests and attaches a fresh `csv-quick-profiler.zip` to the release.
4. In the Claude app, delete the old skill and upload the new zip.

## Design notes

- **95% rule for types.** A column counts as numeric if at least 95% of its values parse as numbers, so one typo doesn't turn it into text. The stray values are still listed, never hidden.
- **Outliers** use Tukey's IQR rule (outside Q1 − 1.5×IQR to Q3 + 1.5×IQR). It's simple, well known and doesn't assume normally distributed data.
- **No dependencies**, so the skill runs anywhere Claude has Python.
