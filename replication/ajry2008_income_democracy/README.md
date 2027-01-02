# Acemoglu, Johnson, Robinson & Yared (2008), Tables 2 to 7

*Income and Democracy*, American Economic Review 98(3), 808-842.

- **Code:** [replicate.py](replicate.py)
- **Results:** [results/tables.md](results/tables.md), and every number at full
  precision in [results/comparison.csv](results/comparison.csv)
- **Table for a paper:** Table 2 in [LaTeX](results/table2.tex) and
  [Word](results/table2.docx), built with `vm.etable`

Table 2, column (4), Arellano-Bond GMM with income at t-2 as an outside instrument:

```python
vm.abond("democracy ~ C(t) + lagged_income", data=df, entity="code", time="t",
         step="one-step", collapse=False, small=False, exogenous=["C(t)"],
         gmm_lags={"lagged_income": None}, instruments={"income_two_ago": "passthru"})
# income -0.129 (0.076), as the paper prints
```

## Run it

With [uv](https://docs.astral.sh/uv/), which installs everything for you:

```bash
uv run replicate.py
```

Or with pip:

```bash
pip install "verimetrics>=2.3.0" openpyxl python-docx
python replicate.py
```

## How close is it?

371 of 372 published numbers match at the precision the paper prints. The other is the
standard error of income in Table 3, column (3): 0.127 in print, 0.163 here. The
printed number repeats the one in the row above and looks like a copying slip.

## Notes

- **Not reproduced:** Table 1 (descriptive statistics), and Table 8 and the figures,
  which cover 500 years.
- **Printed values** come from the transcription in
  [opxie1/income-and-democracy-replication](https://github.com/opxie1/income-and-democracy-replication),
  an independent replication in R, which also noticed the slip. We did not have the
  paper itself to check them against.
- **Data** are the authors' workbook, downloaded from a pinned commit of
  [mariiadzholos-git/ajry2008-income-democracy-replication](https://github.com/mariiadzholos-git/ajry2008-income-democracy-replication)
  and verified by checksum. It is not redistributed here.
- This checks that the published numbers can be reproduced, not whether the conclusion
  holds.
