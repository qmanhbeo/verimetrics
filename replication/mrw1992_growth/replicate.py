# /// script
# requires-python = ">=3.10"
# dependencies = ["verimetrics>=2.1.0,<3", "python-docx"]
# ///
"""Replicate Tables I to VI of Mankiw, Romer & Weil (1992) with verimetrics.

"A Contribution to the Empirics of Economic Growth", Quarterly Journal of Economics
107(2), 407-437.

Does the Solow model explain why some countries are rich and others poor?

Run:  uv run replicate.py
It downloads the data, runs the regressions, compares each number with the
printed one, and writes results/tables.md and results/comparison.csv.
"""
import hashlib
import io
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pandas as pd

import verimetrics as vm

# The paper's appendix table, from a pinned copy.
DATA_URL = (
    "https://raw.githubusercontent.com/HariharanJayashankar/mrw1992/"
    "4f5bae9f8d9899cea700c3cc922b946dee93a1ea/data/mrw.csv"
)
DATA_SHA256 = "4f785e49e96ac8cdbcdb038a2faab3281200a137b55fe66265f1901a9cff5264"

# Printed in the paper: (estimate, standard error), or a single number. Columns are
# the non-oil (98), intermediate (75) and OECD (22) samples.
PUBLISHED = {
    "Table I: textbook Solow model": {
        "Constant": [
            ("5.48", "1.59"), ("5.36", "1.55"), ("7.97", "2.48")],
        "ln(I/GDP)": [
            ("1.42", "0.14"), ("1.31", "0.17"), ("0.50", "0.43")],
        "ln(n+g+d)": [
            ("-1.97", "0.56"), ("-2.01", "0.53"), ("-0.76", "0.84")],
        "Adjusted R-squared": [
            ("0.59",), ("0.59",), ("0.01",)],
        "s.e.e.": [
            ("0.69",), ("0.61",), ("0.38",)],
    },
    "Table I, restricted": {
        "Constant": [
            ("6.87", "0.12"), ("7.10", "0.15"), ("8.62", "0.53")],
        "ln(I/GDP) - ln(n+g+d)": [
            ("1.48", "0.12"), ("1.43", "0.14"), ("0.56", "0.36")],
        "Adjusted R-squared": [
            ("0.59",), ("0.59",), ("0.06",)],
        "s.e.e.": [
            ("0.69",), ("0.61",), ("0.37",)],
        "P-value of the restriction": [
            ("0.38",), ("0.26",), ("0.79",)],
        "Implied alpha": [
            ("0.60", "0.02"), ("0.59", "0.02"), ("0.36", "0.15")],
    },
    "Table II: augmented Solow model": {
        "Constant": [
            ("6.89", "1.17"), ("7.81", "1.19"), ("8.63", "2.19")],
        "ln(I/GDP)": [
            ("0.69", "0.13"), ("0.70", "0.15"), ("0.28", "0.39")],
        "ln(n+g+d)": [
            ("-1.73", "0.41"), ("-1.50", "0.40"), ("-1.07", "0.75")],
        "ln(SCHOOL)": [
            ("0.66", "0.07"), ("0.73", "0.10"), ("0.76", "0.29")],
        "Adjusted R-squared": [
            ("0.78",), ("0.77",), ("0.24",)],
        "s.e.e.": [
            ("0.51",), ("0.45",), ("0.33",)],
    },
    "Table II, restricted": {
        "Constant": [
            ("7.86", "0.14"), ("7.97", "0.15"), ("8.71", "0.47")],
        "ln(I/GDP) - ln(n+g+d)": [
            ("0.73", "0.12"), ("0.71", "0.14"), ("0.29", "0.33")],
        "ln(SCHOOL) - ln(n+g+d)": [
            ("0.67", "0.07"), ("0.74", "0.09"), ("0.76", "0.28")],
        "Adjusted R-squared": [
            ("0.78",), ("0.77",), ("0.28",)],
        "s.e.e.": [
            ("0.51",), ("0.45",), ("0.32",)],
        "P-value of the restriction": [
            ("0.41",), ("0.89",), ("0.97",)],
        "Implied alpha": [
            ("0.31", "0.04"), ("0.29", "0.05"), ("0.14", "0.15")],
        "Implied beta": [
            ("0.28", "0.03"), ("0.30", "0.04"), ("0.37", "0.12")],
    },
    "Table III: unconditional convergence": {
        "Constant": [
            ("-0.266", "0.380"), ("0.587", "0.433"), ("3.69", "0.68")],
        "ln(Y60)": [
            ("0.0943", "0.0496"), ("-0.00423", "0.05484"), ("-0.341", "0.079")],
        "Adjusted R-squared": [
            ("0.03",), ("-0.01",), ("0.46",)],
        "s.e.e.": [
            ("0.44",), ("0.41",), ("0.18",)],
        "Implied lambda": [
            ("-0.00360", "0.00219"), ("0.00017", "0.00218"), ("0.0167", "0.0023")],
    },
    "Table IV: conditional convergence": {
        "Constant": [
            ("1.93", "0.83"), ("2.23", "0.86"), ("2.19", "1.17")],
        "ln(Y60)": [
            ("-0.141", "0.052"), ("-0.228", "0.057"), ("-0.351", "0.066")],
        "ln(I/GDP)": [
            ("0.647", "0.087"), ("0.644", "0.104"), ("0.392", "0.176")],
        "ln(n+g+d)": [
            ("-0.299", "0.304"), ("-0.464", "0.307"), ("-0.753", "0.341")],
        "Adjusted R-squared": [
            ("0.38",), ("0.35",), ("0.62",)],
        "s.e.e.": [
            ("0.35",), ("0.33",), ("0.15",)],
        "Implied lambda": [
            ("0.00606", "0.00182"), ("0.0104", "0.0019"), ("0.0173", "0.0019")],
    },
    "Table V: conditional convergence, with human capital": {
        "Constant": [
            ("3.04", "0.83"), ("3.69", "0.91"), ("2.81", "1.19")],
        "ln(Y60)": [
            ("-0.289", "0.062"), ("-0.366", "0.067"), ("-0.398", "0.070")],
        "ln(I/GDP)": [
            ("0.524", "0.087"), ("0.538", "0.102"), ("0.335", "0.174")],
        "ln(n+g+d)": [
            ("-0.505", "0.288"), ("-0.551", "0.288"), ("-0.844", "0.334")],
        "ln(SCHOOL)": [
            ("0.233", "0.060"), ("0.271", "0.081"), ("0.223", "0.144")],
        "Adjusted R-squared": [
            ("0.46",), ("0.43",), ("0.65",)],
        "s.e.e.": [
            ("0.33",), ("0.30",), ("0.15",)],
        "Implied lambda": [
            ("0.0137", "0.0019"), ("0.0182", "0.0020"), ("0.0203", "0.0020")],
    },
    "Table VI: Table V, restricted": {
        "Constant": [
            ("2.46", "0.48"), ("3.09", "0.53"), ("3.55", "0.63")],
        "ln(Y60)": [
            ("-0.299", "0.061"), ("-0.372", "0.067"), ("-0.402", "0.069")],
        "ln(I/GDP) - ln(n+g+d)": [
            ("0.500", "0.082"), ("0.506", "0.095"), ("0.396", "0.152")],
        "ln(SCHOOL) - ln(n+g+d)": [
            ("0.238", "0.060"), ("0.266", "0.080"), ("0.236", "0.141")],
        "Adjusted R-squared": [
            ("0.46",), ("0.44",), ("0.66",)],
        "s.e.e.": [
            ("0.33",), ("0.30",), ("0.15",)],
        "P-value of the restriction": [
            ("0.40",), ("0.42",), ("0.47",)],
        "Implied lambda": [
            ("0.0162", "0.0019"), ("0.0186", "0.0019"), ("0.0206", "0.0020")],
        "Implied alpha": [
            ("0.48", "0.07"), ("0.44", "0.07"), ("0.38", "0.13")],
        "Implied beta": [
            ("0.23", "0.05"), ("0.23", "0.06"), ("0.23", "0.11")],
    },
}

NAMES = {
    "Intercept": "Constant", "lny60": "ln(Y60)", "invest": "ln(I/GDP)", "labor": "ln(n+g+d)",
    "educ": "ln(SCHOOL)", "invest_less_labor": "ln(I/GDP) - ln(n+g+d)",
    "educ_less_labor": "ln(SCHOOL) - ln(n+g+d)",
}


def download(url, sha256):
    with urlopen(url, timeout=60) as response:
        raw = response.read()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise RuntimeError(f"{url} is not the file this script expects.")
    return raw


def load_data():
    df = pd.read_csv(io.BytesIO(download(DATA_URL, DATA_SHA256)))
    df["lny85"], df["lny60"] = np.log(df["rgdpw85"]), np.log(df["rgdpw60"])
    df["growth"] = df["lny85"] - df["lny60"]
    # Technology growth plus depreciation is taken to be 0.05 a year.
    df["labor"] = np.log(df["popgrowth"] / 100 + 0.05)
    df["invest"], df["educ"] = np.log(df["i_y"] / 100), np.log(df["school"] / 100)
    df["invest_less_labor"] = df["invest"] - df["labor"]
    df["educ_less_labor"] = df["educ"] - df["labor"]
    return [df[df[sample] == 1] for sample in ("n", "i", "o")]


def delta(fit, terms, function):
    """A function of the coefficients, with its standard error by the delta method."""
    b = fit.coefficients[terms].to_numpy()
    step = 1e-6 * np.eye(len(b))
    slope = np.array([(function(b + h) - function(b - h)) / 2e-6 for h in step])
    return function(b), float(np.sqrt(slope @ fit.vcov().loc[terms, terms] @ slope))


def convergence_rate(b):
    """lambda in 1 - exp(-25 lambda), minus the coefficient on ln(Y60)."""
    return -np.log(1 + b[0]) / 25


def share(k):
    """Output elasticities from slopes b = share / (1 - sum of shares)."""
    return lambda b: b[k] / (1 + b.sum())


def growth_share(k):
    """The same when b is multiplied by the distance covered, minus the ln(Y60) slope."""
    return lambda b: b[k + 1] / (-b[0] + b[1:].sum())


def regression(data, y, terms):
    fit = vm.ols(f"{y} ~ {' + '.join(terms)}", data=data, vcov="iid")
    cells = {NAMES[t]: (fit.coefficients[t], fit.std_errors[t]) for t in ("Intercept", *terms)}
    cells["Adjusted R-squared"], cells["s.e.e."] = (fit.adj_r_squared,), (fit.rsd,)
    if terms[0] == "lny60":
        cells["Implied lambda"] = delta(fit, ["lny60"], convergence_rate)
    return fit, cells


def restricted(data, y, start, terms):
    """The slopes on the logs add up to zero, which the model implies."""
    fit, cells = regression(data, y, [*start, *(f"{t}_less_labor" for t in terms)])
    free = vm.ols(f"{y} ~ {' + '.join([*start, *terms, 'labor'])}", data=data, vcov="iid")
    R = pd.Series(1.0, [*terms, "labor"])
    V = free.vcov().loc[R.index, R.index]
    t = free.coefficients[R.index].sum() / np.sqrt(R @ V @ R)
    cells["P-value of the restriction"] = (two_sided(t, free.df_resid),)
    slopes = [*start, *(f"{t}_less_labor" for t in terms)]
    for k, name in enumerate(("Implied alpha", "Implied beta")[:len(terms)]):
        cells[name] = delta(fit, slopes, (growth_share if start else share)(k))
    return fit, cells


def two_sided(t, df):
    from scipy.stats import t as student

    return 2 * student.sf(abs(t), df)


def check(value, printed):
    """Compare at the precision the paper printed."""
    target = Decimal(printed.replace(",", ""))
    rounded = Decimal(repr(float(value))).quantize(
        Decimal(1).scaleb(target.as_tuple().exponent), rounding=ROUND_HALF_UP)
    return "match" if rounded == target else "DIFFERENT"


def write_results(published, estimates, notes):
    """published: {table: {row: [(coefficient, se) per column]}}, as printed."""
    rows, lines = [], []
    for table, body in published.items():
        width = max(len(cells) for cells in body.values())
        lines += [f"## {table}", "", "| |" + "".join(f" ({c}) |" for c in range(1, width + 1)),
                  "|---" * (width + 1) + "|"]
        for row, cells in body.items():
            shown = []
            for col, printed in enumerate(cells, start=1):
                if not printed:
                    shown.append("")
                    continue
                parts = []
                for stat, text in zip(("coefficient", "standard error"), printed):
                    value = estimates[table, row, col][stat == "standard error"]
                    status = check(value, text)
                    rows.append({"table": table, "row": row, "column": col, "statistic": stat,
                                 "published": text, "verimetrics": f"{value:.6f}", "status": status})
                    places = len(text.partition(".")[2])
                    ours = f"{value:,.{places}f}" + (" ✗" if status != "match" else "")
                    parts.append((ours, text))
                ours = parts[0][0] + (f" ({parts[1][0]})" if len(parts) > 1 else "")
                theirs = parts[0][1] + (f" ({parts[1][1]})" if len(parts) > 1 else "")
                shown.append(f"**{ours}**<br>{theirs}")
            lines.append(f"| {row} | " + " | ".join(shown) + " |")
        lines.append("")
    comparison = pd.DataFrame(rows)
    n_match = int((comparison["status"] == "match").sum())
    top = [f"{len(comparison)} published numbers checked: **{n_match} match** at the printed "
           f"precision, {len(comparison) - n_match} differ (marked ✗).", "",
           "Each cell is **verimetrics** above the published value, with standard errors in "
           "parentheses.", ""]
    results = Path(__file__).resolve().parent / "results"
    results.mkdir(exist_ok=True)
    comparison.to_csv(results / "comparison.csv", index=False)
    (results / "tables.md").write_text("\n".join([*top, *lines, *notes]) + "\n", encoding="utf-8")
    print(top[0].replace("**", ""))
    print(f"Saved to {results}")



def manuscript_tables(fits):
    """Table II as a reader would put it in a paper."""
    table = vm.etable(fits, names=["Non-oil", "Intermediate", "OECD"], labels=NAMES, digits=2,
                      stats=("nobs", "adj_r2"))
    save_table(table, Path(__file__).resolve().parent / "results" / "table2.tex",
               "The augmented Solow model (Table II)", "tab:mrw2")


def save_table(table, path, caption, label):
    """Write a vm.etable table as LaTeX (path) and as Word (same name, .docx)."""
    path.write_text(table.to_latex(caption=caption, label=label) + "\n", encoding="utf-8")
    table.to_docx(path.with_suffix(".docx"), caption=caption)


def main():
    estimates, table_ii = {}, []
    models = [
        lambda d: regression(d, "lny85", ["invest", "labor"]),
        lambda d: restricted(d, "lny85", [], ["invest"]),
        lambda d: regression(d, "lny85", ["invest", "labor", "educ"]),
        lambda d: restricted(d, "lny85", [], ["invest", "educ"]),
        lambda d: regression(d, "growth", ["lny60"]),
        lambda d: regression(d, "growth", ["lny60", "invest", "labor"]),
        lambda d: regression(d, "growth", ["lny60", "invest", "labor", "educ"]),
        lambda d: restricted(d, "growth", ["lny60"], ["invest", "educ"]),
    ]
    samples = load_data()
    for table, model in zip(PUBLISHED, models):
        for c, data in enumerate(samples, start=1):
            fit, cells = model(data)
            estimates.update({(table, row, c): values for row, values in cells.items()})
            if table.startswith("Table II:"):
                table_ii.append(fit)
    notes = ["Columns: (1) non-oil countries; (2) intermediate sample; (3) OECD. Standard errors "
             "of implied parameters use the delta method."]
    write_results(PUBLISHED, estimates, notes)
    manuscript_tables(table_ii)


if __name__ == "__main__":
    main()
