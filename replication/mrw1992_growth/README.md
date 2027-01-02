# Mankiw, Romer & Weil (1992), Tables I to VI

*A Contribution to the Empirics of Economic Growth*, Quarterly Journal of Economics
107(2), 407-437.

- **Code:** [replicate.py](replicate.py)
- **Results:** [results/tables.md](results/tables.md), and every number at full
  precision in [results/comparison.csv](results/comparison.csv)
- **Table for a paper:** Table II in [LaTeX](results/table2.tex) and
  [Word](results/table2.docx), built with `vm.etable`

Table II, non-oil countries:

```python
vm.ols("lny85 ~ invest + labor + educ", data=df, vcov="iid")
# 0.70, -1.75 and 0.65; the paper prints 0.69, -1.73 and 0.66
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

171 of 273 published numbers match at the precision the paper prints, and another 85
are within 3%. No conclusion changes.

- **The data are rounded.** The paper's appendix, the only public copy of the data,
  gives population growth, investment and schooling to one decimal. The authors
  evidently used more. Table III needs only GDP, and there every estimate agrees up to
  the last printed digit.
- **The standard errors of the implied speed of convergence differ** in all 12 cases.
  With the printed coefficient -0.289 (0.062) in Table V, the delta method gives 0.0035,
  about twice the printed 0.0019. The other printed ones do not follow from their own
  coefficients either. We do not know how they were computed.
- **One misprint, probably:** the implied speed in Table VI, column (1), is printed as
  0.0162. The coefficient printed above it, -0.299, implies 0.0142.
- **The other 4** are p-values, which are sensitive to the rounding.

## Notes

- **Printed values** were taken from the journal version and the NBER working paper
  3541, which agree where both are legible.
- **Data** are the paper's appendix as typed in
  [HariharanJayashankar/mrw1992](https://github.com/HariharanJayashankar/mrw1992),
  downloaded from a pinned commit and verified by checksum. They are not redistributed
  here.
- This checks that the published numbers can be reproduced, not whether the conclusion
  holds.
