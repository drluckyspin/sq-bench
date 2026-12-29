# sq header detection: summary

sq almost never invents a header, but it misses many real ones.
On Wiki (42,472 files), the FP / FN rates are sq 0.19% / 39.02%, DuckDB 40.90% / 0.00%, and Python 1.14% / 14.79%.
On Data.gov (8,506 files), they are sq 0.37% / 14.16%, DuckDB 12.52% / 0.41%, and Python 3.97% / 6.28%.

sq goes wrong on files where every column is text: it missed the header in 16,402 of 16,403 such Wiki files, because it only sees a header when the first row doesn't fit a column's type.
On Data.gov, 358 of its 1,188 misses are files whose only numeric columns use thousands separators ("2,672"), which sq reads as text. That looks like the easiest win.
The run also exposed two sq bugs: a hang when a column name contains a newline, and a UNIQUE constraint error on blank column names. Repros are in NOTES.md.

Versions: sq v0.59.0, DuckDB 2.0.1, Python 3.12.3. This ran on a cloud Linux VM, so no local dev build of sq was tested.
Differences from the paper: a fresh Data.gov sample (its old API is gone, so I ported the sampler to the new one), files capped at 5 MB, and five small harness fixes listed in NOTES.md.
The Wiki baselines pass your checks: DuckDB's FP rate is 40.90% against the paper's 40.50%, and Python's FN rate is 14.79% against 9.95%, higher but in range. Tool errors are at most 1.2%.
