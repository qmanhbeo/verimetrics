# Cheng & Hoekstra (2013), Tables 3 to 6

*Does Strengthening Self-Defense Law Deter Crime or Escalate Violence? Evidence from
Expansions to Castle Doctrine*, Journal of Human Resources 48(3), 821-854.

- **Code:** [replicate.py](replicate.py)
- **Results:** [results/tables.md](results/tables.md), and every number at full
  precision in [results/comparison.csv](results/comparison.csv)
- **Table for a paper:** Table 5, Panel A in [LaTeX](results/table5_panel_a.tex) and
  [Word](results/table5_panel_a.docx), built with `vm.etable`

Table 5, Panels A and C, column (2):

```python
vm.fe("l_homicide ~ cdl + C(region):C(year)", data=df, entity="sid", time="year",
      cluster="sid", weights="popwt")
# 0.0946 (0.0279): about 9% more homicides, as the paper prints
vm.nbreg("homicide_c ~ cdl + C(region):C(year) + C(year) + C(sid)", data=df,
         cluster="sid", offset="log_population")
# 0.0734 (0.0305), as the paper prints
```

## Run it

With [uv](https://docs.astral.sh/uv/), which installs everything for you:

```bash
uv run replicate.py
```

Or with pip:

```bash
pip install "verimetrics>=2.3.0" python-docx
python replicate.py
```

## How close is it?

All 250 published numbers match at the precision the paper prints: 60 regressions of
other crimes, 30 least-squares and 17 negative binomial regressions of homicides, and
the rest of Table 6.

## Notes

- **Two details the paper leaves out,** found by matching: the covariates are in logs
  where they are rates or dollars, and the least-squares models of the *number* of
  justifiable homicides (Table 6, Panel D) also control for the log of population.
- **One model the paper could not fit.** Table 6, Panel E, column (6) is printed as NA
  because Stata did not converge. `vm.nbreg` does; the estimate is not in the tables.
- **Not reproduced:** the appendix and the simulations.
- **Data** are the authors', as packaged with Scott Cunningham's *Causal Inference: The
  Mixtape*, downloaded from a pinned commit of
  [scunning1975/mixtape](https://github.com/scunning1975/mixtape) and verified by
  checksum. They are not redistributed here.
- This checks that the published numbers can be reproduced, not whether the conclusion
  holds.
