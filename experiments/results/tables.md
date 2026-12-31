# Results

Written by `make run-header-training`. [What they mean](../README.md).

## Data.gov

8,338 copies with a header, 8,352 without. Unreadable files and title rows are left out.

| Candidate | Headers missed | Data read as header | Wrong |
|---|---|---|---|
| sq | 77 | 72 | 0.89% |
| repeat-fill | 74 | 75 | 0.89% |
| repeat-words | 77 | 72 | 0.89% |
| commas | 61 | 61 | 0.73% |
| money | 56 | 62 | 0.71% |
| years | 67 | 72 | 0.83% |
| index | 76 | 72 | 0.89% |
| base | 49 | 62 | 0.67% |
| rules | 49 | 62 | 0.67% |
| shape | 61 | 32 | 0.56% |
| letters | 51 | 35 | 0.52% |
| vectors | 61 | 42 | 0.62% |
| letters+vectors | 51 | 37 | 0.53% |
| trees | 59 | 22 | 0.49% |
| minilm-paper | 68 | 44 | 0.67% |
| minilm | 58 | 41 | 0.59% |

## Data.gov, text columns only

8,036 copies with a header, 8,037 without. Unreadable files and title rows are left out.

| Candidate | Headers missed | Data read as header | Wrong |
|---|---|---|---|
| sq | 122 | 760 | 5.49% |
| repeat-fill | 113 | 996 | 6.90% |
| repeat-words | 122 | 768 | 5.54% |
| commas | 122 | 761 | 5.49% |
| money | 122 | 761 | 5.49% |
| years | 120 | 760 | 5.48% |
| index | 122 | 760 | 5.49% |
| base | 120 | 761 | 5.48% |
| rules | 120 | 769 | 5.53% |
| shape | 207 | 125 | 2.07% |
| letters | 147 | 132 | 1.74% |
| vectors | 286 | 212 | 3.10% |
| letters+vectors | 112 | 154 | 1.65% |
| trees | 141 | 96 | 1.47% |
| minilm-paper | 300 | 430 | 4.54% |
| minilm | 182 | 130 | 1.94% |

## Wiki

42,472 copies with a header, 42,472 without. Unreadable files and title rows are left out.

| Candidate | Headers missed | Data read as header | Wrong |
|---|---|---|---|
| sq | 809 | 288 | 1.29% |
| repeat-fill | 344 | 319 | 0.78% |
| repeat-words | 163 | 367 | 0.62% |
| commas | 809 | 288 | 1.29% |
| money | 809 | 289 | 1.29% |
| years | 809 | 288 | 1.29% |
| index | 809 | 288 | 1.29% |
| base | 809 | 289 | 1.29% |
| rules | 163 | 368 | 0.63% |
| shape | 2 | 139 | 0.17% |
| letters | 0 | 143 | 0.17% |
| vectors | 1 | 278 | 0.33% |
| letters+vectors | 0 | 193 | 0.23% |
| trees | 12 | 71 | 0.10% |

## Wiki without `label` and `description`

42,472 copies with a header, 42,472 without. Unreadable files and title rows are left out.

| Candidate | Headers missed | Data read as header | Wrong |
|---|---|---|---|
| sq | 815 | 312 | 1.33% |
| repeat-fill | 350 | 351 | 0.83% |
| repeat-words | 169 | 431 | 0.71% |
| commas | 815 | 312 | 1.33% |
| money | 815 | 313 | 1.33% |
| years | 815 | 312 | 1.33% |
| index | 815 | 313 | 1.33% |
| base | 815 | 314 | 1.33% |
| rules | 169 | 433 | 0.71% |
| shape | 139 | 166 | 0.36% |
| letters | 73 | 166 | 0.28% |
| vectors | 57 | 298 | 0.42% |
| letters+vectors | 14 | 211 | 0.26% |
| trees | 126 | 94 | 0.26% |

## GitTables

4,253 files, each as it is and without its first three rows. Candidates disagree on 459 of the files as they are, and each of those was read.

| Candidate | Headers missed | Data read as header | Same, first rows removed | Fixed | Broken | Wrong | Fewer errors than `base` (95% interval) |
|---|---|---|---|---|---|---|---|
| sq | 198 | 113 | 220 | 0 | 0 | 8.11% | -14% (-18 to -11) |
| repeat-fill | 189 | 127 | 252 | 9 | 14 | 8.54% | -20% (-26 to -16) |
| repeat-words | 192 | 132 | 255 | 6 | 19 | 8.67% | -22% (-28 to -17) |
| commas | 196 | 113 | 220 | 2 | 0 | 8.08% | -14% (-18 to -10) |
| money | 194 | 113 | 220 | 4 | 0 | 8.06% | -14% (-18 to -10) |
| years | 197 | 113 | 220 | 1 | 0 | 8.10% | -14% (-18 to -11) |
| index | 117 | 113 | 220 | 81 | 0 | 7.15% | -1% (-2 to -0) |
| base | 112 | 113 | 220 | 86 | 0 | 7.10% | 0% (0 to 0) |
| rules | 106 | 132 | 255 | 92 | 19 | 7.66% | -8% (-12 to -5) |
| shape | 101 | 23 | 99 | 203 | 16 | 4.49% | 37% (30 to 44) |
| letters | 138 | 29 | 102 | 194 | 50 | 5.03% | 29% (23 to 36) |
| vectors | 124 | 36 | 121 | 194 | 43 | 5.17% | 27% (21 to 34) |
| letters+vectors | 121 | 36 | 125 | 192 | 38 | 5.18% | 27% (21 to 34) |
| trees | 45 | 7 | 58 | 280 | 21 | 3.16% | 56% (47 to 66) |
| minilm-paper | 113 | 62 | 160 | 173 | 37 | 5.80% | 18% (13 to 24) |
| minilm | 136 | 30 | 109 | 200 | 55 | 5.10% | 28% (22 to 35) |

"Fixed" and "Broken" compare each candidate with `sq` on the files as they are.

"Wrong" adds an estimate of the mistakes that all candidates share: 11 in the random 295 files that were read, so about 159 in all.

`trees` makes 30% fewer errors than `shape` (22 to 40).
