# Miguel, Satyanath & Sergenti (2004), Tables 2 to 5

*Economic Shocks and Civil Conflict: An Instrumental Variables Approach*, Journal of
Political Economy 112(4), 725-753.

- **Code:** [replicate.py](replicate.py)
- **Results:** [results/tables.md](results/tables.md), and every number at full
  precision in [results/comparison.csv](results/comparison.csv)
- **Table for a paper:** Table 4 in [LaTeX](results/table4.tex) and
  [Word](results/table4.docx), built with `vm.etable`

Table 4, column (6), with rainfall growth as the instruments:

```python
vm.iv("any_prio ~ C(ccode) + C(ccode):trend | gdp_g + gdp_g_l ~ GPCP_g + GPCP_g_l",
      data=df, cluster="ccode", convention="r")
# growth last year: -2.55 (1.10), as the paper prints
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

215 of 217 published numbers match at the precision the paper prints. The other 2 are
standard errors in Table 5, column (2): 2.63 and 1.69 here, 2.62 and 1.70 in print.

## Notes

- **Signs.** The copy of the paper we could read loses minus signs when its text is
  extracted. We compared sizes, and took the signs from our estimates. They agree with
  the signs the paper's text describes.
- **Not reproduced:** Table 1 (descriptive statistics) and the appendix.
- **Data** are the authors', downloaded from a pinned commit of
  [ninoug/mss2004-replication](https://github.com/ninoug/mss2004-replication) and
  verified by checksum. They are not redistributed here.
- This checks that the published numbers can be reproduced, not whether the conclusion
  holds. Ciccone (2011) disputes the use of rainfall growth rather than its level.
