# /// script
# requires-python = ">=3.10"
# dependencies = ["verimetrics>=2.3.0,<3", "openpyxl", "scipy", "python-docx"]
# ///
"""Replicate Tables 2 to 7 of Acemoglu, Johnson, Robinson & Yared (2008) with verimetrics.

"Income and Democracy", American Economic Review 98(3), 808-842.

Rich countries are more democratic. Do countries become more democratic when they
grow richer?

Run:  uv run replicate.py
It downloads the data, runs the regressions, compares each number with the
printed one, and writes results/tables.md and results/comparison.csv.
"""
import hashlib
import io
import warnings
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pandas as pd
from scipy.stats import f as f_dist

import verimetrics as vm

# The authors' workbook, from a pinned copy.
DATA_URL = (
    "https://raw.githubusercontent.com/mariiadzholos-git/ajry2008-income-democracy-replication/"
    "88be54efd68b00ed9848aa953b9703ee34eed817/data/"
    "Income-and-Democracy-Data-AER-adjustment-data.xlsx"
)
DATA_SHA256 = "e71893dc2bee9c40cb492bcb392488d502da18f4e7e4a5e1f974aeeee2366df4"

# Printed in the paper: (coefficient, standard error), or a single number.
PUBLISHED = {
    "Table 2: Freedom House democracy": {
        "Democracy, lagged": [
            ("0.706", "0.035"), ("0.379", "0.051"), ("0.469", "0.100"), ("0.489", "0.085"), (),
            (), ("-0.025", "0.088"), ("0.226", "0.123"), ("-0.581", "0.198")],
        "P-value, democracy lags": [
            (), (), (), (), (), ("0.00",), (), (), ()],
        "Log GDP per capita, lagged": [
            ("0.072", "0.010"), ("0.010", "0.035"), ("-0.104", "0.107"), ("-0.129", "0.076"),
            ("0.054", "0.046"), (), ("0.053", "0.066"), ("-0.318", "0.180"), ("-0.030", "0.156")],
        "P-value, income lags": [
            (), (), (), (), (), ("0.33",), (), (), ()],
        "Observations": [
            ("945",), ("945",), ("838",), ("838",), ("958",), ("2895",), ("457",), ("338",),
            ("192",)],
        "Countries": [
            ("150",), ("150",), ("127",), ("127",), ("150",), ("148",), ("127",), ("118",),
            ("118",)],
        "R-squared": [
            ("0.73",), ("0.80",), (), (), ("0.76",), ("0.93",), ("0.77",), (), ("0.89",)],
    },
    "Table 3: Polity democracy": {
        "Democracy, lagged": [
            ("0.749", "0.034"), ("0.449", "0.063"), ("0.582", "0.127"), ("0.590", "0.106"), (),
            (), ("0.060", "0.091"), ("0.309", "0.134"), ("-0.516", "0.165")],
        "P-value, democracy lags": [
            (), (), (), (), (), ("0.00",), (), (), ()],
        "Log GDP per capita, lagged": [
            ("0.053", "0.010"), ("-0.006", "0.039"), ("-0.413", "0.127"), ("-0.351", "0.127"),
            ("-0.011", "0.055"), (), ("0.007", "0.070"), ("-0.368", "0.190"),
            ("-0.126", "0.164")],
        "P-value, income lags": [
            (), (), (), (), (), ("0.53",), (), (), ()],
        "Observations": [
            ("854",), ("854",), ("747",), ("747",), ("880",), ("3701",), ("419",), ("302",),
            ("168",)],
        "Countries": [
            ("136",), ("136",), ("114",), ("114",), ("136",), ("134",), ("114",), ("107",),
            ("100",)],
        "R-squared": [
            ("0.77",), ("0.82",), (), (), ("0.77",), ("0.96",), ("0.77",), (), ("0.87",)],
    },
    "Table 4: robustness, Freedom House": {
        "Democracy, lagged": [
            ("0.283", "0.058"), ("0.472", "0.092"), ("0.362", "0.052"), ("0.436", "0.085"),
            ("0.353", "0.053"), ("0.480", "0.087"), ("0.351", "0.055"), ("0.499", "0.097")],
        "Log GDP per capita, lagged": [
            ("-0.031", "0.049"), ("-0.262", "0.128"), ("0.005", "0.035"), ("-0.151", "0.078"),
            ("0.015", "0.041"), ("-0.008", "0.139"), ("-0.001", "0.049"), ("-0.121", "0.182")],
        "Log population, lagged": [
            (), (), (), (), ("-0.109", "0.100"), ("-0.001", "0.113"), ("-0.042", "0.108"),
            ("0.049", "0.143")],
        "Education, lagged": [
            (), (), (), (), (), (), ("-0.007", "0.020"), ("-0.020", "0.026")],
        "Observations": [
            ("630",), ("567",), ("908",), ("823",), ("863",), ("731",), ("676",), ("589",)],
        "Countries": [
            ("90",), ("81",), ("128",), ("124",), ("142",), ("120",), ("95",), ("92",)],
        "R-squared": [
            ("0.80",), (), ("0.79",), (), ("0.80",), (), ("0.77",), ()],
    },
    "Table 5: savings rate as the instrument": {
        "Democracy, lagged": [
            (), (), ("0.359", "0.054"), (), ("0.363", "0.056"), ("0.427", "0.100"), (), (), ()],
        "P-value, democracy lags": [
            (), (), (), (), (), (), (), ("0.00",), ()],
        "Log GDP per capita, lagged": [
            ("0.233", "0.013"), ("0.044", "0.051"), ("0.009", "0.038"), ("-0.035", "0.094"),
            ("-0.020", "0.081"), ("-0.228", "0.102"), ("-0.036", "0.191"), ("-0.074", "0.113"),
            ("0.016", "0.095")],
        "Labor share, lagged": [
            (), (), (), (), (), (), ("0.250", "0.199"), (), ()],
        "First stage: democracy": [
            (), (), (), (), ("0.144", "0.066"), (), (), (), ()],
        "First stage: p-value, democracy lags": [
            (), (), (), (), (), (), (), ("0.24",), ()],
        "First stage: labor share": [
            (), (), (), (), (), (), ("0.329", "0.187"), (), ()],
        "First stage: savings rate, t-2": [
            (), (), (), ("1.356", "0.277"), ("1.343", "0.270"), (), ("1.202", "0.315"),
            ("1.173", "0.254"), ("1.022", "0.218")],
        "First stage: savings rate, t-3": [
            (), (), (), (), (), (), (), (), ("0.720", "0.182")],
        "Observations": [
            ("900",), ("900",), ("891",), ("900",), ("891",), ("764",), ("471",), ("733",),
            ("796",)],
        "Countries": [
            ("134",), ("134",), ("134",), ("134",), ("134",), ("124",), ("98",), ("124",),
            ("125",)],
        "First-stage R-squared": [
            (), (), (), ("0.96",), ("0.96",), (), ("0.98",), ("0.97",), ("0.97",)],
    },
    "Table 6: trade-weighted world income as the instrument": {
        "Democracy, lagged": [
            (), (), ("0.376", "0.051"), (), ("0.393", "0.057"), ("0.478", "0.094"), (), (), ()],
        "Log GDP per capita, lagged": [
            ("0.233", "0.013"), ("0.038", "0.045"), ("0.001", "0.034"), ("-0.213", "0.150"),
            ("-0.120", "0.105"), ("-0.133", "0.077"), ("-0.202", "0.130"), ("-0.198", "0.160"),
            ("-0.217", "0.149")],
        "Trade-weighted democracy": [
            (), (), (), (), (), (), ("-0.137", "0.635"), (), ()],
        "First stage: democracy": [
            (), (), (), (), ("0.169", "0.063"), (), (), (), ()],
        "First stage: trade-weighted democracy": [
            (), (), (), (), (), (), ("-1.195", "0.959"), (), ()],
        "First stage: world income, t-1": [
            (), (), (), ("0.402", "0.083"), ("0.421", "0.082"), (), ("0.441", "0.070"), (),
            ("0.529", "0.180")],
        "First stage: world income, t-2": [
            (), (), (), (), (), (), (), ("0.341", "0.090"), ("-0.127", "0.206")],
        "Observations": [
            ("906",), ("906",), ("895",), ("906",), ("895",), ("812",), ("906",), ("906",),
            ("906",)],
        "Countries": [
            ("124",), ("124",), ("124",), ("124",), ("124",), ("122",), ("124",), ("124",),
            ("124",)],
        "First-stage R-squared": [
            (), (), (), ("0.95",), ("0.96",), (), ("0.95",), ("0.95",), ("0.95",)],
    },
    "Table 7, Panel A: 1875-2000, every 25 years": {
        "Democracy, lagged": [
            ("0.487", "0.085"), ("0.192", "0.119"), ("0.439", "0.143"), (), ("0.212", "0.140")],
        "Log GDP per capita, lagged": [
            ("0.116", "0.034"), ("-0.020", "0.093"), ("-0.495", "0.266"), ("0.003", "0.092"),
            ("0.074", "0.118")],
        "Observations": [
            ("150",), ("150",), ("125",), ("150",), ("78",)],
        "Countries": [
            ("25",), ("25",), ("25",), ("25",), ("13",)],
        "R-squared": [
            ("0.55",), ("0.65",), (), ("0.63",), ("0.72",)],
    },
    "Table 7, Panel B: 1900-2000, every 50 years": {
        "Democracy, lagged": [
            ("0.233", "0.070"), ("-0.248", "0.124"), ("0.319", "0.148"), (), ("-0.266", "0.188")],
        "Log GDP per capita, lagged": [
            ("0.191", "0.043"), ("0.039", "0.110"), ("-0.411", "0.194"), ("-0.004", "0.092"),
            ("0.028", "0.222")],
        "Observations": [
            ("111",), ("111",), ("74",), ("111",), ("48",)],
        "Countries": [
            ("37",), ("37",), ("37",), ("37",), ("16",)],
        "R-squared": [
            ("0.49",), ("0.72",), (), ("0.70",), ("0.69",)],
    },
}


def download(url, sha256):
    with urlopen(url, timeout=60) as response:
        raw = response.read()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise RuntimeError(f"{url} is not the file this script expects.")
    return raw


def load_sheet(raw, sheet, lags, income="lrgdpch", extra=()):
    """One panel, with calendar lags L1_x, L2_x, ... of its variables."""
    df = pd.read_excel(io.BytesIO(raw), sheet_name=sheet).rename(columns={"year_numeric": "t"})
    names = [c for c in ("fhpolrigaug", "polity4", income, *extra) if c in df]
    for k in range(1, lags + 1):
        past = df[["code", "t", *names]].assign(t=df["t"] + k)
        df = df.merge(past.rename(columns={c: f"L{k}_{c}" for c in names}),
                      on=["code", "t"], how="left")
    return df


class Column:
    """The cells of one column of a table."""

    def __init__(self, estimates, table, number):
        self.cell = lambda row, *values: estimates.__setitem__((table, row, number), values)

    def fit(self, fit, terms, stage=""):
        for term, row in terms.items():
            self.cell(f"{stage}{row}", fit.coefficients[term], fit.std_errors[term])

    def counts(self, rows, r2=None, label="R-squared"):
        self.cell("Observations", len(rows))
        self.cell("Countries", rows["code"].nunique())
        if r2 is not None:
            self.cell(label, r2)

    def joint_test(self, fit, terms, row, clusters):
        """F test with as many denominator degrees of freedom as clusters, less one."""
        b, V = fit.coefficients[terms], fit.vcov().loc[terms, terms]
        F = float(b @ np.linalg.solve(V, b)) / len(terms)
        self.cell(row, f_dist.sf(F, len(terms), clusters - 1))


DEM, INC = "Democracy, lagged", "Log GDP per capita, lagged"
POP, EDUC = "Log population, lagged", "Education, lagged"
AGES = ["age_veryyoung", "age_young", "age_midage", "age_old"]


def ols(col, df, y, terms, controls=(), country=True, cluster="code"):
    """Pooled or fixed-effects least squares with year effects."""
    rows = df.dropna(subset=[y, *terms, *controls])
    fit = vm.ols(" + ".join([f"{y} ~ C(t)", *["C(code)"] * country, *terms, *controls]),
                 data=rows, cluster=cluster)
    col.fit(fit, {t: r for t, r in terms.items() if r})
    col.counts(rows, fit.r_squared)
    return fit


def arellano_bond(col, df, y, terms, extra, controls=(), sample=None):
    """One-step difference GMM: levels of y from t-2 back, and one outside instrument.

    Lags may come from outside the sample, so the sample is set through the
    instrument: a row without it is not used.
    """
    sample = df["sample"] == 1 if sample is None else sample
    data = df.assign(z=df[extra].where(sample))
    own, *others = terms
    fit = vm.abond(" + ".join([f"{y} ~ C(t)", *others, *controls]), data=data,
                   entity="code", time="t", step="one-step", collapse=False, small=False,
                   exogenous=["C(t)", *[t for t in others if t != others[0]], *controls],
                   gmm_lags={others[0]: None}, instruments={"z": "passthru"})
    col.fit(fit, {f"L1.{y}": terms[own], **{t: terms[t] for t in others}})
    col.cell("Observations", fit.n_obs)
    col.cell("Countries", fit.n_entities)
    return fit


def dynamic_table(estimates, table, y, five, annual, ten, twenty):
    """Tables 2 and 3."""
    terms = {f"L1_{y}": DEM, "L1_lrgdpch": INC}
    at = lambda c: Column(estimates, table, c)  # noqa: E731
    base = five[five["sample"] == 1]
    fits = [ols(at(1), base, y, terms, country=False), ols(at(2), base, y, terms)]

    # Anderson and Hsiao: first differences, with levels at t-2 as instruments.
    d = base.assign(dy=base[y] - base[f"L1_{y}"], ddem=base[f"L1_{y}"] - base[f"L2_{y}"],
                    dinc=base["L1_lrgdpch"] - base["L2_lrgdpch"])
    d = d.dropna(subset=["dy", "ddem", "dinc", f"L2_{y}", "L2_lrgdpch"])
    fit = vm.iv(f"dy ~ C(t) | ddem + dinc ~ L2_{y} + L2_lrgdpch", data=d, cluster="code",
                convention="r")
    at(3).fit(fit, {"ddem": DEM, "dinc": INC})
    at(3).counts(d)

    fits.append(arellano_bond(at(4), five, y, terms, "L2_lrgdpch"))
    fits.append(ols(at(5), base, y, {"L1_lrgdpch": INC}))

    dem, inc = [f"L{k}_{y}" for k in range(1, 6)], [f"L{k}_lrgdpch" for k in range(1, 6)]
    yearly = annual[annual["sample"] == 1].dropna(subset=[y, *dem, *inc])
    fit = ols(at(6), yearly, y, dict.fromkeys(dem + inc))
    at(6).joint_test(fit, dem, "P-value, democracy lags", yearly["code"].nunique())
    at(6).joint_test(fit, inc, "P-value, income lags", yearly["code"].nunique())

    fits.append(ols(at(7), ten[ten["sample"] == 1], y, terms))
    fits.append(arellano_bond(at(8), ten, y, terms, "L2_lrgdpch"))
    fits.append(ols(at(9), twenty[twenty["sample"] == 1], y, terms))
    return fits


def robustness_table(estimates, table, df):
    """Table 4: balanced panel, no former Soviet bloc, covariates."""
    y = "fhpolrigaug"
    terms = {f"L1_{y}": DEM, "L1_lrgdpch": INC}
    at = lambda c: Column(estimates, table, c)  # noqa: E731
    base = df["sample"] == 1
    western = base & (df["socialist"] != 1)
    ols(at(1), df[df["samplebalancefe"] == 1], y, terms)
    arellano_bond(at(2), df[df["year"] >= 1960], y, terms, "L2_lrgdpch",
                  sample=df["samplebalancegmm"] == 1)
    ols(at(3), df[western], y, terms)
    arellano_bond(at(4), df, y, terms, "L2_lrgdpch", sample=western)
    more = ["L1_medage", *[f"L1_{a}" for a in AGES]]
    with_pop = {**terms, "L1_lpop": POP}
    with_both = {**with_pop, "L1_education": EDUC}
    for c, t in ((5, with_pop), (7, with_both)):
        ols(at(c), df[base], y, t, more)
        arellano_bond(at(c + 1), df, y, t, "L2_lrgdpch", more)


def iv_table(estimates, table, df, instrument, control, change, more):
    """Tables 5 and 6. ``more`` lists columns 8 and 9: (controls, instruments)."""
    y = "fhpolrigaug"
    dem, inc = f"L1_{y}", "L1_lrgdpch"
    at = lambda c: Column(estimates, table, c)  # noqa: E731
    base = df[df["sample"] == 1]
    first_sample = base.dropna(subset=[y, inc, *instrument])
    ols(at(1), first_sample, y, {inc: INC}, country=False)
    ols(at(2), first_sample, y, {inc: INC})
    ols(at(3), first_sample, y, {dem: DEM, inc: INC})
    arellano_bond(at(6), df, y, {dem: DEM, inc: INC}, change)

    for c, controls, instruments in ((4, {}, instrument), (5, {dem: DEM}, instrument),
                                     (7, control, instrument), *more):
        rows = base.dropna(subset=[y, inc, *controls, *instruments])
        exog = " + ".join(["C(t)", "C(code)", *controls])
        fit = vm.iv(f"{y} ~ {exog} | {inc} ~ {' + '.join(instruments)}", data=rows,
                    cluster="code", convention="r")
        first = vm.ols(f"{inc} ~ {exog} + {' + '.join(instruments)}", data=rows, cluster="code")
        at(c).fit(fit, {inc: INC})
        at(c).fit(first, instruments, "First stage: ")
        at(c).counts(rows, first.r_squared, "First-stage R-squared")
        if len(controls) > 1:  # three lags of democracy, tested jointly
            n = rows["code"].nunique()
            at(c).joint_test(fit, list(controls), "P-value, democracy lags", n)
            at(c).joint_test(first, list(controls),
                             "First stage: p-value, democracy lags", n)
        else:
            at(c).fit(fit, controls)
            at(c).fit(first, {t: r.split(",")[0].lower() for t, r in controls.items()},
                      "First stage: ")


def long_run_table(estimates, table, df):
    """Table 7. Some countries share Maddison's income series, hence the clusters."""
    y = "polity4"
    terms = {f"L1_{y}": DEM, "L1_lrgdpmad": INC}
    at = lambda c: Column(estimates, table, c)  # noqa: E731
    base = df[df["sample"] == 1]
    ols(at(1), base, y, terms, country=False, cluster="madid")
    ols(at(2), base, y, terms, cluster="madid")
    arellano_bond(at(3), df, y, terms, "L2_lrgdpmad")
    ols(at(4), base, y, {"L1_lrgdpmad": INC}, cluster="madid")
    ols(at(5), base[base["noextrapolation"] == 1], y, terms, cluster="madid")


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



def save_table(table, path, caption, label):
    """Write a vm.etable table as LaTeX (path) and as Word (same name, .docx)."""
    path.write_text(table.to_latex(caption=caption, label=label) + "\n", encoding="utf-8")
    table.to_docx(path.with_suffix(".docx"), caption=caption)


def manuscript_tables(fits):
    """Table 2 as a reader would put it in a paper, without the columns on
    differenced and annual data, whose terms have other names."""
    y = "fhpolrigaug"
    table = vm.etable(fits, names=[f"({c})" for c in (1, 2, 4, 5, 7, 8, 9)],
                      keep=[f"L1_{y}", f"L1.{y}", "L1_lrgdpch"],
                      labels={f"L1_{y}": DEM, f"L1.{y}": DEM + " (GMM)", "L1_lrgdpch": INC},
                      digits=3, stats=("nobs", "vcov"))
    save_table(table, Path(__file__).resolve().parent / "results" / "table2.tex",
               "Income and democracy, Table 2 (Freedom House)", "tab:ajry2")


def main():
    # Each column restates its dummies, so the omitted ones are no news.
    warnings.simplefilter("ignore", vm.CollinearityWarning)
    raw = download(DATA_URL, DATA_SHA256)
    five = load_sheet(raw, "5 Year Panel", 3, extra=[
        "nsave", "laborshare", "worldincome", "lpop", "medage", "education", *AGES])
    five["change_savings"] = five["L2_nsave"] - five["L3_nsave"]
    five["change_world"] = five["L1_worldincome"] - five["L2_worldincome"]
    annual = load_sheet(raw, "Annual Panel", 5)
    ten, twenty = load_sheet(raw, "10 Year Panel", 2), load_sheet(raw, "20 Year Panel", 2)

    estimates = {}
    t2, t3, t4, t5, t6, t7a, t7b = PUBLISHED
    fits = dynamic_table(estimates, t2, "fhpolrigaug", five, annual, ten, twenty)
    dynamic_table(estimates, t3, "polity4", five, annual, ten, twenty)
    robustness_table(estimates, t4, five)
    savings = {"L2_nsave": "savings rate, t-2"}
    world, older = {"L1_worldincome": "world income, t-1"}, {"L2_worldincome": "world income, t-2"}
    lags = {f"L{k}_fhpolrigaug": DEM for k in (1, 2, 3)}
    iv_table(estimates, t5, five, savings, {"L1_laborshare": "Labor share, lagged"},
             "change_savings",
             [(8, lags, savings), (9, {}, {**savings, "L3_nsave": "savings rate, t-3"})])
    iv_table(estimates, t6, five, world, {"worlddemocracy": "Trade-weighted democracy"},
             "change_world", [(8, {}, older), (9, {}, {**world, **older})])
    for table, sheet in ((t7a, "25 Year Panel"), (t7b, "50 Year Panel")):
        long_run_table(estimates, table, load_sheet(raw, sheet, 2, income="lrgdpmad"))

    notes = [
        "Tables 2 and 3 columns: (1) pooled OLS; (2) country fixed effects; (3) Anderson-Hsiao "
        "IV; (4) Arellano-Bond GMM; (5) fixed effects without lagged democracy, all on "
        "five-year data; (6) annual data, five lags; (7), (8) ten-year data, fixed effects and "
        "GMM; (9) twenty-year data.", "",
        "Table 4 columns: (1), (2) balanced panel; (3), (4) without the former Soviet bloc; "
        "(5), (6) population, median age and age structure; (7), (8) also education. Odd columns "
        "are fixed effects, even ones GMM.", "",
        "Tables 5 and 6 columns: (1) pooled OLS; (2), (3) fixed effects; (4), (5), (7)-(9) 2SLS "
        "with fixed effects; (6) GMM.", "",
        "Table 7 columns: (1) pooled OLS; (2), (4), (5) fixed effects, (5) without extrapolated "
        "incomes; (3) GMM.", "",
        "Year effects everywhere. Standard errors allow for correlation within countries."]
    write_results(PUBLISHED, estimates, notes)
    manuscript_tables(fits)


if __name__ == "__main__":
    main()
