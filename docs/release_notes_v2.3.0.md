# verimetrics 2.3.0

Replicating sixteen more papers and package examples found wrong numbers in the
difference-in-differences, regression discontinuity, count, ordered and censored
models; all are fixed and checked against R or Stata. `vm.etable` now writes Word
tables. Upgrade with `pip install -U verimetrics`.

2.2.0 was not uploaded to PyPI, so 2.3.0 also carries its changes: fixes in `psm`,
`abond` and formulas on Stata data, and a new default in `abond` that changes its
results. See [the 2.2.0 notes](release_notes_v2.2.0.md) if you are coming from 2.1.0.

## Re-run your difference-in-differences models

- **`did_cs` (Callaway and Sant'Anna)** with more than one treated cohort: the
  standard errors of cells and of every aggregate were wrong, and the overall effects
  weighted cohorts equally instead of by size (-0.043 where R's `did` gives -0.031 on
  its own example). `bootstrap=True` replaced the estimate by the mean of the draws,
  and a cohort whose preceding period was missing was dropped without a warning.
- **`did_sa` (Sun and Abraham)**: never-treated units coded with a year outside the
  data, such as 10000, were treated as a cohort (one cell came out 5.73 where fixest
  gives 0.35); the overall effect covered only the first period after treatment
  (-5.19 where fixest gives -1.13); R-squared was wrong.
- **`event_study`** now refuses an omitted period that is not in the data, as Stata and
  fixest do. It used to use another baseline without a word.

## Re-run these if you used them

- **`rdd` without `rdrobust` installed**: standard errors with repeated running values
  and in fuzzy designs (0.257 instead of 0.170 in our example), points exactly at the
  bandwidth, the Imbens-Kalyanaraman bandwidth, and missing values.
- **`poisson(vcov="iid")`** returned robust standard errors; weighted robust errors
  were too small.
- **`nbreg`**: with `fixed_effects=`, standard errors were 15 to 20% too small in our
  example; a list of clusters used only the first; `dispersion="mean"` was not the NB1
  model it promised; weights were ignored in standard errors; and the fit could stop
  short of the maximum on a few thousand rows (a coefficient of 0.287 instead of 0.218).
- **`ols` with two-way clusters, `nls` with any**: no small-sample correction, so errors
  were 2.6% too small with 23 clusters. They now equal `fixest`'s and `reghdfe`'s.
- **Two-step `gmm`** returned nonsense when a group with its own dummy had one
  observation.
- **`ologit` and `oprobit`**: `.vcov()` with `vcov="iid"` gave the cutpoint rows on
  another scale.
- **`tobit`, `ologit`, `oprobit` and `poisson`** now converge fully; estimates could be
  off in the fifth digit.
- **`gmm(vcov="HAC")` without `cluster=`** ignored `lags`; two-step covariances were
  not symmetric; `iv(...).vcov()` with HC0, HC2 or HC3 did not match the reported
  standard errors.

## Changed

- **`nbreg` is fast with many dummies** (60 used to hang), and `nbreg` and `poisson`
  accept every formula term.
- **`iv` and `gmm` leave out redundant instruments and collinear regressors** with a
  warning, as Stata's `ivregress` does. `collinear="raise"` restores the old error.
- **`abond(system=True)` works for any model**, and reproduces Roodman (2009).
- `ols` and `fe` accept every term the formula language does; `fe` and `iv` drop rows
  with a missing fixed-effect column with a warning, as Stata does.
- `iv` and `gmm` handle large samples: 330,000 rows with 180 instruments take half a
  minute.

## New

- **`cluster=` in `logit`, `probit`, `ologit` and `oprobit`**, and two-way clusters in
  `iv`.
- `abond(instruments=)` for instruments from outside the model, and
  `margins(at="mean", dummy=True)`, which is Stata's `dprobit`.
- **`vm.etable([...]).to_docx("table.docx")`** writes a Word table with stars,
  standard errors in parentheses, the summary rows and the note. Install the extra
  with `pip install verimetrics[docx]`.
- **Sixteen more [replications](https://github.com/qmanhbeo/verimetrics/blob/main/replication/README.md)**, twenty-one in all:
  Acemoglu et al. (2008), Cheng and Hoekstra (2013), Mankiw, Romer and Weil (1992),
  Miguel et al. (2004), Nunn (2008), Nunn and Wantchekon (2011),
  Angrist and Krueger (1991), Angrist and Lavy (1999), Roodman (2009), Lee (2008),
  Callaway and Sant'Anna (2021), Sun and Abraham (2021), Zeileis, Kleiber and Jackman
  (2008), and the worked examples of Henningsen (tobit), Christensen (ordered logit)
  and Koenker (quantile regression). Most also save their tables as LaTeX and Word.
- **The [parity page](https://github.com/qmanhbeo/verimetrics/blob/main/docs/parity.md)** now lists 431 reference tests, 150 against
  Stata and 281 against R.

See the [changelog](https://github.com/qmanhbeo/verimetrics/blob/main/CHANGELOG.md) for every change.
