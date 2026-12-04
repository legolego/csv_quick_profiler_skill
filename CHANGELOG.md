# Changelog

## Unreleased
- matrix chart highlights duplicate rows in blue and numeric outlier cells in red, with a legend
- chart is now drawn when a file has duplicates or outliers but no missing values
- chart tests moved into `tests/` so CI runs them; removed the stray copy inside the skill folder

## v1.1.0
- missing-values chart (SVG, no dependencies)

## v1.0.0
- First release: types, missing values, unique counts, duplicates, IQR outliers,
  non-numeric values in numeric columns, inconsistent text variants.
- Auto-detects comma, semicolon, tab and pipe delimiters.
- Clear message for empty and header-only files (found during testing).
- Unit tests and GitHub Actions workflow that builds the upload zip on release.
