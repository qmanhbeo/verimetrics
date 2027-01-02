# Nunn (2008), Tables III, IV and A.2

*The Long-Term Effects of Africa's Slave Trades*, Quarterly Journal of Economics
123(1), 139-176.

- **Code:** [replicate.py](replicate.py)
- **Results:** [results/tables.md](results/tables.md), and every number at full
  precision in [results/comparison.csv](results/comparison.csv)
- **Table for a paper:** Table III in [LaTeX](results/table3.tex) and
  [Word](results/table3.docx), built with `vm.etable`

Table IV, column (2), with distances to the slave markets as instruments:

```python
vm.iv("income ~ C(colonizer) | exports ~ atlantic + indian + saharan + red_sea",
      data=df, vcov="iid", convention="r")
# -0.201 (0.047), as the paper prints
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

181 of 188 published numbers match at the precision the paper prints. The other 7:

- **Table IV, column (4)** has three: -0.221 (0.076) here against -0.248 (0.071), and
  the F-statistic. The first stage, the OLS version, and the Hausman and Sargan tests
  of the same column all match, so the data and the specification do too. We do not
  know where the printed estimate comes from.
- **4 numbers** differ in the last digit, such as an R-squared of 0.504999.

## Notes

- **Not reproduced:** the confidence regions of Table IV (Moreira's conditional
  likelihood ratio test, which verimetrics does not have), the last row of Table A.2,
  and Tables I, II and A.1, which hold no estimates.
- **Data** are the author's, downloaded from a pinned commit of
  [abdikhaliq-jama/econ-replication-project](https://github.com/abdikhaliq-jama/econ-replication-project)
  and verified by checksum. They are not redistributed here.
- This checks that the published numbers can be reproduced, not whether the conclusion
  holds.
