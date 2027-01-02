# Nunn & Wantchekon (2011), Tables 1, 2, 3, 5 and 6

*The Slave Trade and the Origins of Mistrust in Africa*, American Economic Review
101(7), 3221-3252.

- **Code:** [replicate.py](replicate.py)
- **Results:** [results/tables.md](results/tables.md), and every number at full
  precision in [results/comparison.csv](results/comparison.csv)
- **Table for a paper:** Table 2 in [LaTeX](results/table2.tex) and
  [Word](results/table2.docx), built with `vm.etable`

Table 5, 2SLS with errors clustered by ethnicity and by district:

```python
vm.iv(f"trust_neighbors ~ {controls} | ln_export_area ~ distsea", data=df,
      cluster=["murdock_name", "district"], convention="r")
# -0.245 (0.070), as the paper prints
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

179 of 182 published numbers match at the precision the paper prints. The other 3 are
standard errors that differ in the last digit or two. There, verimetrics agrees with
the logs the authors posted with their data: 0.0215 (printed 0.022), 0.0322 (0.033) and
0.0765 (0.075).

## Notes

- **Not reproduced:** the spatial (Conley) errors of Table 1, the Hausman tests of
  Tables 5 and 6, Table 4 (ratios of coefficients), and Tables 7 to 10.
- **Two-way clusters.** The authors' `cgmreg` sets negative eigenvalues of the
  covariance to zero in Tables 1 to 3, and so does `vm.ols`.
- **Data** are the authors' replication package, downloaded from a pinned commit of
  [UW-CSSS-564/nunn_wantchekon_2011_replication](https://github.com/UW-CSSS-564/nunn_wantchekon_2011_replication)
  and verified by checksum. They are not redistributed here.
- This checks that the published numbers can be reproduced, not whether the conclusion
  holds.
