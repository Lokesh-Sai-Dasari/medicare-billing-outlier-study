# Results

This file is the record of the real run behind the README. Every number in it was copied from that run's output (`out/report.md`, `out/metrics.json` and the console log); none was typed from memory or estimated.

## When, where, with what

| Item | Value |
|---|---|
| Date of the run | 2026-12-24 |
| Machine | Laptop, 11th Gen Intel Core i7-11800H @ 2.30 GHz (8 cores, 16 threads), 15.8 GB RAM, no GPU used |
| Operating system | Windows 11 Home (Windows-11-10.0.26300-SP0) |
| Python | 3.12.4 |
| Packages | duckdb 2.0.1, numpy 2.5.5, pandas 3.1.2, scikit-learn 1.10.0, matplotlib 3.11.2, requests 2.34.2, pytest 9.2.0 |

## Commands, in the order they were run

Run from the project folder in Git Bash on Windows (`.venv/Scripts/python` is the virtual environment's Python).

```
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install --upgrade pip
.venv/Scripts/python -m pip install duckdb scikit-learn numpy pandas matplotlib pytest requests
.venv/Scripts/python -m pytest -q
.venv/Scripts/python run.py --smoke
.venv/Scripts/python -u run.py --smoke --data-dir data/_cold_check
.venv/Scripts/python -u run.py
```

`--data-dir data/_cold_check` points the smoke run at an empty folder, to time it without cached downloads; the folder was deleted afterwards. `pytest`, the smoke run and the full run were each repeated after every code change. The versions that the third command installed were then pinned in `requirements.txt`, and `pip install -r requirements.txt --dry-run` confirmed that the pinned file resolves to the installed set.

| Command | Outcome |
|---|---|
| `pytest -q` | 50 passed (about 2 to 5 seconds) |
| `run.py --smoke` | passed. With an empty cache it took 11.5 s in the final run (5.7 s of that is downloading); three earlier empty-cache runs took 30.8 s, 16.9 s and 20.6 s. With the files cached it took 2.7 s. |
| `run.py` (full) | passed. The first run, which downloaded the data, took 240.5 s. Five reruns on cached files took 99.5 s, 107.1 s, 120.9 s, 147.9 s and 106.7 s; the last one is the run reported below. |

The final full run spent 21.0 s in SQL, 78.6 s in the Isolation Forest (5 seeds of 200 trees each) and 5.4 s in scoring, and its peak memory was 1,810 MB. The program was changed between the reruns (report wording, extra report tables, the chart legend, memory reporting, the tie check), never the features or the rankings, and all six full runs printed the same recall and lift for the three rankings.

## Data versions

| File | Source | Size | Server "Last-Modified" | SHA-256 |
|---|---|---|---|---|
| Provider file, data year 2019 | `https://data.cms.gov/sites/default/files/2025-11/ac110c46-3429-4f3c-9348-56f0a5312cb8/MUP_PHY_R25_P07_V20_D19_Prov.csv` | 459,418,436 bytes | Fri, 07 Nov 2025 16:49:24 GMT | `bd789342af70524356be846953a5c1943a041e423760c4c481f6dd64178f79b4` |
| Provider-and-service file, data year 2019 | `https://data.cms.gov/sites/default/files/2025-11/7befba27-752e-47a8-a76c-6c6d4f74f2e3/MUP_PHY_R25_P04_V20_D19_Prov_Svc.csv` | 3,176,102,801 bytes | Thu, 06 Nov 2025 17:57:37 GMT | `8543d0fa56341c1bfb18766d45dac55662423669a98e3ff49eb73235a1595487` |
| Exclusion list | `https://oig.hhs.gov/exclusions/downloadables/UPDATED.csv` | 15,666,672 bytes | Thu, 10 Dec 2026 14:38:09 GMT | `af5addad6153c81b10233b3b29bf7b4c9890a4a9010898a60a97e3aab17c8992` |

All three were downloaded on 2026-12-24 by `run.py` itself (the two CMS files took 30.1 s and 104.1 s). The CMS file addresses come from the catalog at `https://data.cms.gov/data.json`, datasets "Medicare Physician & Other Practitioners - by Provider" and "- by Provider and Service", data year 2019.

## Row counts

| Item | Count |
|---|---|
| Rows in the provider file (one per provider) | 1,155,870 |
| Rows in the provider-and-service file | 10,140,228 |
| Providers kept (United States, known state and specialty) | 1,155,773 |
| ...of which individuals / organisations | 1,095,844 / 59,929 |
| Specialties / states and territories | 99 / 59 |
| Medicare payment covered | $105.84 billion |
| Rows on the exclusion list | 84,316 |
| ...with a usable NPI | 9,116 (8,936 distinct) |
| ...first excluded after 2019 | 4,377 |
| Exclusion dates on the list | 1977-07-01 to 2026-12-20 |

The 1,155,773 providers kept are the file's rows minus those outside the United States or with an unknown state. Of these, 61 had no peer group of at least 30 and 8 were already excluded by the end of 2019, which leaves 1,155,704 providers that were ranked.

## Labels: how few there are

- Providers who billed in 2019 and were first excluded after 2019: **1,023**.
- Of those, 0 had no peer group and could not be ranked, leaving **1,023** labelled providers (465 with a billing-related exclusion type).
- Providers who billed in 2019 but were already excluded by the end of 2019: 8 (dropped, because flagging them proves nothing).
- By exclusion year: 2020: 39, 2021: 65, 2022: 154, 2023: 170, 2024: 234, 2025: 175, 2026: 186.
- By exclusion type: 1128b4: 381, 1128a1: 351, 1128a4: 144, 1128a3: 73, 1128a2: 40, 1128b7: 30, other types: 23.
- The list only carries people and companies that are excluded *today*, and most rows have no NPI, so the true number of later-excluded billers is higher than this.

Exclusion type codes: 1128b4 is a licence revocation, suspension or surrender; 1128a1 is a conviction for a program-related crime; 1128a4 is a felony controlled-substance conviction; 1128a3 is a felony health-care-fraud conviction; 1128a2 is a conviction for patient abuse or neglect; 1128b7 is fraud, kickbacks and other prohibited activities. "Billing-related" in this project means types 1128a1, 1128a3, 1128b1, 1128b6 and 1128b7. That grouping is this project's own reading of the exclusion authorities, not an official category.

## Peer groups and features

- Peer groups: **2,742** (median size 159). Minimum size 30.
  - same specialty and state: 1,136,882 providers in 2,648 groups
  - same specialty, all states (state cell too small): 18,830 providers in 94 groups
  - no peer group (left out): 61 providers
- Features, each turned into a robust z-score inside the peer group (share of ranked providers that have the feature):
  - payment per patient (100.0%)
  - services per patient (100.0%)
  - payment per service (100.0%)
  - billed charge vs. allowed amount (100.0%)
  - number of patients (100.0%)
  - share of payment from drugs (89.4%)
  - share of office visits billed at the top level (44.8%)
  - share of payment from one billing code (94.6%)
- 954 of 21,289 peer-group x feature cells had no usable spread or too few values and were not scored.

## Results: all 1,023 later-excluded providers

| Ranking | Flagged | Found | Recall (95% interval) | Lift (95% interval) | Precision | p vs. random |
|---|---|---|---|---|---|---|
| Baseline: total Medicare payment | top 1% (11,558) | 27 of 1,023 | 2.6% (1.7% to 3.6%) | 2.64x (1.66 to 3.62) | 0.23% | <0.0001 |
| Peer-group robust z-score | top 1% (11,558) | 34 of 1,023 | 3.3% (2.2% to 4.5%) | 3.32x (2.25 to 4.50) | 0.29% | <0.0001 |
| Isolation Forest on peer z-scores | top 1% (11,558) | 36 of 1,023 | 3.5% (2.4% to 4.7%) | 3.52x (2.44 to 4.69) | 0.31% | <0.0001 |
| Peer z-score, largest single feature | top 1% (11,558) | 23 of 1,023 | 2.2% (1.4% to 3.2%) | 2.25x (1.37 to 3.23) | 0.20% | 0.0006 |
| Baseline: total Medicare payment | top 5% (57,786) | 121 of 1,023 | 11.8% (9.9% to 13.8%) | 2.37x (1.97 to 2.76) | 0.21% | <0.0001 |
| Peer-group robust z-score | top 5% (57,786) | 108 of 1,023 | 10.6% (8.7% to 12.5%) | 2.11x (1.74 to 2.50) | 0.19% | <0.0001 |
| Isolation Forest on peer z-scores | top 5% (57,786) | 121 of 1,023 | 11.8% (9.9% to 13.8%) | 2.37x (1.97 to 2.76) | 0.21% | <0.0001 |
| Peer z-score, largest single feature | top 5% (57,786) | 84 of 1,023 | 8.2% (6.5% to 10.0%) | 1.64x (1.31 to 1.99) | 0.15% | <0.0001 |

Recall is the share of the later-excluded providers that land in the flagged group. Lift is recall divided by the share flagged (1.00x is a random pick). Precision is the share of the flagged providers that were later excluded. Intervals are percentile bootstraps over the labelled providers (10,000 resamples, seed 20261224). The p-value is a one-sided label-shuffling test (10,000 shuffles). "Peer z-score, largest single feature" is a sensitivity check and not one of the three compared rankings.

Ties: for "Peer z-score, largest single feature" 34,737 providers share the score at the top 1% cut-off, so which of them are flagged is decided by a seeded random tie-break and that row is partly luck. The three compared rankings have no such tie at either cut-off.

## Results: the 465 billing-related exclusions only

| Ranking | Flagged | Found | Recall (95% interval) | Lift (95% interval) | Precision | p vs. random |
|---|---|---|---|---|---|---|
| Baseline: total Medicare payment | top 1% (11,558) | 20 of 465 | 4.3% (2.6% to 6.2%) | 4.30x (2.58 to 6.24) | 0.17% | <0.0001 |
| Peer-group robust z-score | top 1% (11,558) | 22 of 465 | 4.7% (2.8% to 6.7%) | 4.73x (2.80 to 6.67) | 0.19% | <0.0001 |
| Isolation Forest on peer z-scores | top 1% (11,558) | 20 of 465 | 4.3% (2.6% to 6.2%) | 4.30x (2.58 to 6.24) | 0.17% | <0.0001 |
| Peer z-score, largest single feature | top 1% (11,558) | 10 of 465 | 2.2% (0.9% to 3.7%) | 2.15x (0.86 to 3.66) | 0.09% | 0.0199 |
| Baseline: total Medicare payment | top 5% (57,786) | 88 of 465 | 18.9% (15.5% to 22.6%) | 3.78x (3.10 to 4.52) | 0.15% | <0.0001 |
| Peer-group robust z-score | top 5% (57,786) | 62 of 465 | 13.3% (10.3% to 16.6%) | 2.67x (2.06 to 3.31) | 0.11% | <0.0001 |
| Isolation Forest on peer z-scores | top 5% (57,786) | 64 of 465 | 13.8% (10.8% to 17.0%) | 2.75x (2.15 to 3.40) | 0.11% | <0.0001 |
| Peer z-score, largest single feature | top 5% (57,786) | 44 of 465 | 9.5% (6.9% to 12.3%) | 1.89x (1.38 to 2.45) | 0.08% | <0.0001 |

## Whole-list view (AUROC)

| Ranking | AUROC, all later-excluded (95% interval) | AUROC, billing-related only (95% interval) |
|---|---|---|
| Baseline: total Medicare payment | 0.572 (0.553 to 0.590) | 0.628 (0.600 to 0.655) |
| Peer-group robust z-score | 0.606 (0.588 to 0.623) | 0.638 (0.611 to 0.663) |
| Isolation Forest on peer z-scores | 0.604 (0.586 to 0.622) | 0.635 (0.609 to 0.660) |
| Peer z-score, largest single feature | 0.593 (0.575 to 0.610) | 0.622 (0.596 to 0.648) |

## Is one ranking really better than another?

Each row is the difference between two rankings over the same labelled providers, with a paired bootstrap interval.

All later-excluded providers:

| Comparison | Budget | Difference (95% interval) | Clear difference? |
|---|---|---|---|
| Peer z-score minus baseline | top 1% | +0.7 points (-0.7 to +2.1) | no (interval includes 0) |
| Peer z-score minus baseline | top 5% | -1.3 points (-3.6 to +1.2) | no (interval includes 0) |
| Peer z-score minus baseline | whole list (AUROC) | +0.034 (+0.015 to +0.053) | yes |
| Isolation Forest minus baseline | top 1% | +0.9 points (-0.6 to +2.3) | no (interval includes 0) |
| Isolation Forest minus baseline | top 5% | +0.0 points (-2.6 to +2.6) | no (interval includes 0) |
| Isolation Forest minus baseline | whole list (AUROC) | +0.032 (+0.009 to +0.057) | yes |
| Isolation Forest minus peer z-score | top 1% | +0.2 points (-0.6 to +1.0) | no (interval includes 0) |
| Isolation Forest minus peer z-score | top 5% | +1.3 points (-0.1 to +2.6) | no (interval includes 0) |
| Isolation Forest minus peer z-score | whole list (AUROC) | -0.002 (-0.014 to +0.011) | no (interval includes 0) |

Billing-related exclusion types only:

| Comparison | Budget | Difference (95% interval) | Clear difference? |
|---|---|---|---|
| Peer z-score minus baseline | top 1% | +0.4 points (-1.9 to +3.0) | no (interval includes 0) |
| Peer z-score minus baseline | top 5% | -5.6 points (-9.7 to -1.5) | yes |
| Peer z-score minus baseline | whole list (AUROC) | +0.010 (-0.017 to +0.037) | no (interval includes 0) |
| Isolation Forest minus baseline | top 1% | +0.0 points (-2.4 to +2.4) | no (interval includes 0) |
| Isolation Forest minus baseline | top 5% | -5.2 points (-9.7 to -0.9) | yes |
| Isolation Forest minus baseline | whole list (AUROC) | +0.007 (-0.027 to +0.042) | no (interval includes 0) |
| Isolation Forest minus peer z-score | top 1% | -0.4 points (-1.9 to +1.1) | no (interval includes 0) |
| Isolation Forest minus peer z-score | top 5% | +0.4 points (-1.7 to +2.6) | no (interval includes 0) |
| Isolation Forest minus peer z-score | whole list (AUROC) | -0.003 (-0.021 to +0.016) | no (interval includes 0) |

Four of the 18 comparisons have an interval that excludes zero. Two favour the peer-based rankings over the baseline (AUROC over the whole list, all later-excluded providers) and two favour the baseline over the peer-based rankings (recall at the top 5%, billing-related exclusions). With 18 comparisons at the 95% level, about one would be expected to cross that line by luck alone, so these four are evidence, not proof.

## Isolation Forest: does the random seed matter?

| Seed | Recall, top 1% | Recall, top 5% |
|---|---|---|
| 0 | 3.5% | 11.7% |
| 1 | 3.3% | 11.9% |
| 2 | 3.6% | 11.7% |
| 3 | 3.2% | 11.3% |
| 4 | 3.5% | 11.0% |

Across the five seeds recall ranges from 3.2% to 3.6% at the top 1% and from 11.0% to 11.9% at the top 5%. The reported Isolation Forest ranking averages the five seeds.

## Do the rankings flag the same later-excluded providers?

| Budget | Flagged by at least one ranking | Later-excluded among them | Later-excluded flagged by all three |
|---|---|---|---|
| top 1% | 24,765 | 66 | 2 |
| top 5% | 118,024 | 224 | 25 |

The three rankings mostly find different cases: at the top 1%, 66 later-excluded providers are flagged by at least one ranking but only 2 by all three.

## What puts a provider on the outlier report

| Main driver | Providers |
|---|---|
| services per patient | 501 |
| share of payment from drugs | 292 |
| payment per patient | 155 |
| billed charge vs. allowed amount | 26 |
| share of office visits billed at the top level | 21 |
| other features | 5 |

## Where the later-excluded providers are

| Specialty | Providers ranked | Later excluded | Per 10,000 |
|---|---|---|---|
| Family Practice | 84,459 | 183 | 21.7 |
| Internal Medicine | 92,759 | 138 | 14.9 |
| Nurse Practitioner | 140,041 | 103 | 7.4 |
| Psychiatry | 21,985 | 48 | 21.8 |
| Chiropractic | 35,224 | 36 | 10.2 |
| Emergency Medicine | 45,520 | 36 | 7.9 |
| Physical Therapist in Private Practice | 58,804 | 31 | 5.3 |
| Anesthesiology | 39,166 | 30 | 7.7 |
| Podiatry | 15,462 | 29 | 18.8 |
| Obstetrics & Gynecology | 26,360 | 28 | 10.6 |
| Physical Medicine and Rehabilitation | 8,127 | 25 | 30.8 |
| General Practice | 4,774 | 24 | 50.3 |
| Physician Assistant | 83,334 | 23 | 2.8 |
| Certified Registered Nurse Anesthetist (CRNA) | 46,322 | 21 | 4.5 |
| Pain Management | 2,437 | 20 | 82.1 |
| General Surgery | 20,536 | 19 | 9.3 |
| Licensed Clinical Social Worker | 21,773 | 19 | 8.7 |
| Orthopedic Surgery | 21,637 | 18 | 8.3 |
| Clinical Laboratory | 2,836 | 13 | 45.8 |
| Neurology | 14,896 | 12 | 8.1 |
| Otolaryngology | 8,965 | 12 | 13.4 |
| Diagnostic Radiology | 30,868 | 11 | 3.6 |

Only specialties with at least 11 later-excluded providers are shown. The rate differs by a factor of about 30 between the highest and lowest specialty in this table, and a ranking that only compares providers with their own specialty cannot use that.

## Smoke run (Nevada only)

The smoke run is a check that the pipeline works, not a result. It fetched 8,060 provider rows and 76,376 provider-and-service rows through the CMS data API, ranked 7,661 providers in 43 peer groups, and had only 12 later-excluded providers. At the top 1% no ranking found any of them. At the top 5% the baseline found 1 and the other two found 0. With 12 cases this says nothing about which ranking is better, and the report it writes says so. Its peak memory was 230 MB.

## What did not work, and what is uncertain

- No data source failed. The by-Provider file was practical to use whole, so the by-state fallback was not needed for the full run.
- The smoke run asks the data API for 5,000 rows per request (a trial request for 20,000 rows came back with only 6,500) and one request takes 3 to 5 seconds, so it fetches pages four at a time and afterwards checks the row count against the API's own count and looks for duplicate rows.
- The bootstrap resamples only the labelled providers and holds the flagging threshold fixed. With 1,023 labelled providers among 1,155,704 this is a close approximation, but it is an approximation.
- The intervals describe sampling noise in the labels. They do not cover the choice of features, peer-group size or how z-scores are combined; only one alternative combination (the largest single z-score) was run. It did worse, and its top 1% row is partly decided by a random tie-break because z-scores are capped at 10.
- The explanation offered in the README for why the total-payment baseline does best on billing-related exclusions is a guess that this study does not test.
- `ci/github-actions.yml` has not been run on a hosted runner. The same commands were run locally on Windows only.
