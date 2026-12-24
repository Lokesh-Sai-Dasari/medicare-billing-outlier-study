# Medicare billing outlier study

**Question.** Medicare publishes how much every doctor, nurse practitioner, clinic and lab billed it each year. Separately, the federal government publishes a list of people and companies it has banned ("excluded") from all federal health programs, usually after fraud, patient abuse or the loss of a licence. If I look only at the public billing numbers for 2019, can a simple "who bills unusually?" score point at the providers who were excluded in the years *after* 2019?

**Short answer.** A little, and not nearly enough to rely on. Every ranking I tried finds the later-excluded providers 2.1 to 3.5 times more often than picking at random, but even the best one misses 88.2% of them when the top 5% of all providers are flagged. The machine-learning model does not measurably beat a plain average of z-scores, and for the exclusions that are actually about billing, the simplest baseline of all (rank by total dollars paid) finds the most once the top 5% are flagged.

An outlier is not an accusation, so this repository contains no file and no line of text that lists a real provider's name or NPI (the ten-digit national provider ID).

![Recall of each ranking against the share of providers flagged, and the lift of each ranking with its 95% interval](docs/recall_chart.png)

## Why this is worth testing

Outlier reports are a standard tool in claims review: compare each provider with similar providers and send the unusual ones to a human reviewer. The reports are easy to build and hard to check, because nobody knows which of the flagged providers really did something wrong. The exclusion list gives a rare, public, dated answer key. It is a small and imperfect one, which is the point of the exercise: the test shows how much (and how little) a billing-only score can be trusted.

## What the study does

1. **Billing data.** It downloads the 2019 "Medicare Physician & Other Practitioners" files from data.cms.gov: one row per provider (1,155,870 rows) and one row per provider and billing code (10,140,228 rows). A provider is identified by its NPI.
2. **Answer key.** It downloads the HHS Office of Inspector General exclusion list (84,316 rows). Only 9,116 rows carry an NPI, so only those can be matched to billing data. A provider counts as a positive case only if the first exclusion date is **after** 2019, so the test is "would the score have flagged this provider before the exclusion happened?".
3. **Features, in SQL.** DuckDB reads the CSV files from disk and the SQL files in `sql/` compute eight billing features per provider: payment per patient, services per patient, payment per service, how far the billed charge is above the amount Medicare allows, number of patients, share of payment that comes from drugs, share of office visits billed at the most expensive level, and share of payment that comes from a single billing code.
4. **Peer groups.** A provider is compared with providers of the same specialty in the same state when at least 30 of them exist, and with the same specialty nationwide otherwise. This gave 2,742 peer groups with a median size of 159.
5. **Robust z-scores.** Inside each peer group every feature is turned into a z-score, which says how many "typical spreads" a provider sits above or below the group's middle. The middle is the median and the spread is built from the median absolute deviation, so a handful of extreme billers cannot stretch the yardstick they are measured with.
6. **Three rankings are compared.**
   - *Baseline:* rank by total Medicare payment. It needs no peer groups and no statistics.
   - *Peer-group robust z-score:* the average of the eight z-scores, counting only the part above the peer median, because billing less than one's peers is not suspicious.
   - *Isolation Forest:* a standard unsupervised machine-learning model (scikit-learn) that scores how easy it is to separate a provider from everyone else using the same eight z-scores. It never sees the answer key.
7. **Scoring.** For each ranking the study flags the top 1% and the top 5% of providers and counts how many later-excluded providers are among them. *Recall* is the share of later-excluded providers that were flagged. *Lift* is recall divided by the share flagged, so 1.0x means "no better than picking at random". Because there are few positive cases, every number has a 95% bootstrap interval (the labelled providers are resampled 10,000 times) and a label-shuffling test.

Patient demographics (age, race, income status, illness) are in the public file and are deliberately not used, so that no provider is flagged for the kind of patients they serve.

## Results

Full run on 2026-12-24: 1,155,704 providers ranked, of whom **1,023** (0.089%, about 8.9 in every 10,000) were first excluded after 2019. The top 1% is 11,558 providers and the top 5% is 57,786.

| Ranking | Found in top 1% | Lift, top 1% (95% interval) | Found in top 5% | Lift, top 5% (95% interval) | AUROC (95% interval) |
|---|---|---|---|---|---|
| Baseline: rank by total Medicare payment | 27 of 1,023 (2.6%) | 2.64x (1.66 to 3.62) | 121 of 1,023 (11.8%) | 2.37x (1.97 to 2.76) | 0.572 (0.553 to 0.590) |
| Peer-group robust z-score | 34 of 1,023 (3.3%) | 3.32x (2.25 to 4.50) | 108 of 1,023 (10.6%) | 2.11x (1.74 to 2.50) | 0.606 (0.588 to 0.623) |
| Isolation Forest on the peer z-scores | 36 of 1,023 (3.5%) | 3.52x (2.44 to 4.69) | 121 of 1,023 (11.8%) | 2.37x (1.97 to 2.76) | 0.604 (0.586 to 0.622) |
| Random pick (for reference) | 1.0% expected | 1.00x | 5.0% expected | 1.00x | 0.500 |

AUROC is the chance that a later-excluded provider is ranked above one who was not excluded; 0.5 is a coin flip.

What the numbers say:

- **All three rankings beat chance, modestly.** Lift is between 2.1x and 3.5x, and every interval stays above 1.0x.
- **No ranking clearly wins at the top of the list.** At the top 1% the peer z-score and the Isolation Forest find more cases than the baseline (3.3% and 3.5% against 2.6%), but the differences are +0.7 points (95% interval -0.7 to +2.1) and +0.9 points (95% interval -0.6 to +2.3): both intervals include zero. At the top 5% the baseline and the Isolation Forest tie.
- **Over the whole list the peer-based rankings are a little better than the baseline.** The AUROC difference is +0.034 (95% interval +0.015 to +0.053) for the peer z-score and +0.032 (95% interval +0.009 to +0.057) for the Isolation Forest. These are the only two clear wins for peer comparison.
- **The machine-learning model adds nothing measurable over the plain z-score average.** Isolation Forest minus peer z-score is -0.002 (95% interval -0.014 to +0.011) in AUROC, and +1.3 points (95% interval -0.1 to +2.6) in recall at the top 5%.
- **For billing-related exclusions the naive baseline is the best at the top 5%.** Restricting the answer key to the 465 exclusions for fraud, kickbacks or program-related crimes, total payment finds 18.9% against 13.3% (peer z-score) and 13.8% (Isolation Forest). The gaps are -5.6 points (95% interval -9.7 to -1.5) and -5.2 points (95% interval -9.7 to -0.9), and both intervals exclude zero. A likely reason, which this study does not test, is that comparing providers only with their own specialty throws away two real signals: some specialties are excluded far more often than others, and large billers are both more exposed and more likely to be investigated.
- **Where nothing works.** At the top 5% the best ranking still misses 88.2% of the later-excluded providers. Most of them billed like their peers in 2019. Flagging is also expensive: in the Isolation Forest's top 1%, 36 of 11,558 flagged providers were later excluded, which is about 3.1 in every 1,000.

Billing-related exclusions only (465 providers):

| Ranking | Found in top 1% | Lift, top 1% (95% interval) | Found in top 5% | Lift, top 5% (95% interval) |
|---|---|---|---|---|
| Baseline: rank by total Medicare payment | 20 of 465 (4.3%) | 4.30x (2.58 to 6.24) | 88 of 465 (18.9%) | 3.78x (3.10 to 4.52) |
| Peer-group robust z-score | 22 of 465 (4.7%) | 4.73x (2.80 to 6.67) | 62 of 465 (13.3%) | 2.67x (2.06 to 3.31) |
| Isolation Forest on the peer z-scores | 20 of 465 (4.3%) | 4.30x (2.58 to 6.24) | 64 of 465 (13.8%) | 2.75x (2.15 to 3.40) |

`RESULTS.md` has every table from the run, the exact commands, the data versions and the hardware.

## How to run it

Python 3.12 is needed. On Windows:

```
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest -q
.venv\Scripts\python run.py --smoke
.venv\Scripts\python run.py
```

On macOS or Linux, use `python3.12 -m venv .venv` and `.venv/bin/python` in place of `.venv\Scripts\python`.

- `run.py --smoke` pages one small state (Nevada) through the CMS data API and runs the whole pipeline on it. It took 11.5 seconds here from an empty cache. A single state has only about a dozen positive cases, so the smoke run checks that the pipeline works and says nothing about which ranking is better. `--state XX` picks another state.
- `run.py` downloads the two national files (459 MB and 3.18 GB) and the exclusion list (15.7 MB) into `data/`, then runs everything. Here the first run took about 4 minutes including the downloads, and reruns on the cached files took 100 to 150 seconds, with a peak of 1,810 MB of memory.

## What a run writes

Everything goes to `out/` (or `out/smoke/`), which git ignores.

| File | What it is |
|---|---|
| `report.md` | The findings in plain words, with every table. Aggregate numbers only. |
| `metrics.json` | Every number in the report, plus data versions, settings and timings. Aggregate numbers only. |
| `recall_chart.png` | The chart shown above. |
| `outlier_report.csv` | The 1,000 providers furthest above their peers, with the peer group, the feature that drives each score and all eight z-scores. This is the one file with provider IDs, and it is written only to the ignored `out/` folder. It is a list of billing patterns worth a second look and nothing more. |

The chart in `docs/` is a copy of the aggregate chart from the full run, kept so this page can show it.

## Tests and continuous integration

`pytest -q` runs 50 tests in a few seconds with no network access. They cover the robust z-score, the peer-group rule, the label date filter, recall-at-k, lift, AUROC and the bootstrap, and they run the real SQL files on a small made-up dataset and check the SQL against plain-Python versions of the same rules.

A ready-made workflow is in `ci/github-actions.yml`. It is not active where it sits. To turn it on, copy it to `.github/workflows/ci.yml`.

## Limits

- **One year of public totals.** There are no individual claims, dates, diagnoses or referral patterns here, and that is where most real signs of fraud, waste and abuse are found.
- **A narrow answer key.** Exclusion is rare, slow (the cases here were excluded between 2020 and 2026) and often unrelated to billing: the most common reason in this data is a licence action. Most improper billing never ends in exclusion, so "not excluded" does not mean "clean".
- **An incomplete answer key.** The list shows who is excluded today, so reinstated providers are missing, and most rows have no NPI and cannot be matched.
- **Hidden small numbers.** CMS leaves out any billing line with 10 or fewer patients, so small billers are only partly visible, and the visit-level feature exists for under half of the providers.
- **Units are not all alike.** "Services" counts drug units for drug codes, so drug-heavy providers can look extreme on services per patient. That feature is the main driver for half of the outlier report.
- **Peer groups are coarse.** Specialty and state do not separate a hospital-based doctor from an office-based one, or a subspecialist from a generalist.
- **Choices were fixed in advance, not tuned.** The features, the group size of 30 and the way z-scores are combined were set before looking at results. Other reasonable choices would move the numbers; the intervals do not cover that.
- **The CI file has not been run on a hosted runner**, only the same commands locally.

## Layout

```
run.py                  command-line entry point (--smoke or full run)
sql/                    8 SQL files: load, label, features, peer groups, z-scores, scores
outlier_study/          download, DuckDB helpers, Isolation Forest, metrics, report writer
tests/                  50 pytest tests
ci/github-actions.yml   CI workflow (copy to .github/workflows/ to enable)
docs/recall_chart.png   aggregate chart from the full run
RESULTS.md              the full record of the run
```

Data sources: Centers for Medicare & Medicaid Services, "Medicare Physician & Other Practitioners" public use files (data year 2019), and the HHS Office of Inspector General "List of Excluded Individuals/Entities". Both are public U.S. government data.

Built with AI pair-programming (Claude Code); I reviewed and ran it.
