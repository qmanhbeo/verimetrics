# /// script
# requires-python = ">=3.10"
# dependencies = ["verimetrics>=2.3.0,<3", "python-docx"]
# ///
"""Replicate Tables 2 to 5 of Miguel, Satyanath & Sergenti (2004) with verimetrics.

"Economic Shocks and Civil Conflict: An Instrumental Variables Approach", Journal of
Political Economy 112(4), 725-753.

Do bad economic years cause civil wars in Africa? Rainfall moves growth there, and is
hardly caused by war.

Run:  uv run replicate.py
It downloads the data, runs the regressions, compares each number with the
printed one, and writes results/tables.md and results/comparison.csv.
"""
import hashlib
import io
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from urllib.request import urlopen

import pandas as pd

import verimetrics as vm

# The authors' data, from a pinned copy.
DATA_URL = (
    "https://raw.githubusercontent.com/ninoug/mss2004-replication/"
    "50ec15277face588eeffc223a1c5e5631c923c2f/data/raw/mss_repdata.dta"
)
DATA_SHA256 = "003b14061491fc625617e68afbb5604b153eb5326173f7d597de87167b65413c"

# Printed in the paper: (coefficient, standard error), or a single number.
PUBLISHED = {
    "Table 2: rainfall and economic growth": {
        "Rainfall growth, t": [
            ("0.055", "0.016"), ("0.053", "0.017"), ("0.049", "0.017"), ("0.049", "0.018"),
            ("0.053", "0.018")],
        "Rainfall growth, t-1": [
            ("0.034", "0.013"), ("0.032", "0.014"), ("0.028", "0.014"), ("0.028", "0.014"),
            ("0.037", "0.015")],
        "Rainfall growth, t+1": [
            (), (), (), ("0.001", "0.019"), ()],
        "Terms of trade growth, t": [
            (), (), (), (), ("-0.002", "0.023")],
        "Log GDP per capita, 1979": [
            (), ("-0.011", "0.007"), (), (), ()],
        "Democracy, t-1": [
            (), ("0.0000", "0.0007"), (), (), ()],
        "Ethnolinguistic fractionalization": [
            (), ("0.006", "0.044"), (), (), ()],
        "Religious fractionalization": [
            (), ("0.045", "0.044"), (), (), ()],
        "Oil exporter": [
            (), ("0.007", "0.019"), (), (), ()],
        "Log mountainous": [
            (), ("0.001", "0.005"), (), (), ()],
        "Log population, t-1": [
            (), ("-0.009", "0.009"), (), (), ()],
        "R-squared": [
            ("0.02",), ("0.08",), ("0.13",), ("0.13",), ("0.16",)],
        "Root mean square error": [
            ("0.07",), ("0.07",), ("0.07",), ("0.07",), ("0.06",)],
        "Observations": [
            ("743",), ("743",), ("743",), ("743",), ("661",)],
    },
    "Table 3: rainfall and civil conflict": {
        "Rainfall growth, t": [
            ("-0.024", "0.043"), ("-0.062", "0.030")],
        "Rainfall growth, t-1": [
            ("-0.122", "0.052"), ("-0.069", "0.032")],
        "R-squared": [
            ("0.71",), ("0.70",)],
        "Root mean square error": [
            ("0.25",), ("0.22",)],
        "Observations": [
            ("743",), ("743",)],
    },
    "Table 4: economic growth and civil conflict": {
        "Growth, t": [
            ("-0.37", "0.26"), ("-0.33", "0.26"), ("-0.21", "0.20"), ("-0.21", "0.16"),
            ("-0.41", "1.48"), ("-1.13", "1.40"), ("-1.48", "0.82")],
        "Growth, t-1": [
            ("-0.14", "0.23"), ("-0.08", "0.24"), ("0.01", "0.20"), ("0.07", "0.16"),
            ("-2.25", "1.07"), ("-2.55", "1.10"), ("-0.77", "0.70")],
        "Log GDP per capita, 1979": [
            ("-0.067", "0.061"), ("-0.041", "0.050"), ("0.085", "0.084"), (), ("0.053", "0.098"),
            (), ()],
        "Democracy, t-1": [
            ("0.001", "0.005"), ("0.001", "0.005"), ("0.003", "0.006"), (), ("0.004", "0.006"),
            (), ()],
        "Ethnolinguistic fractionalization": [
            ("0.24", "0.26"), ("0.23", "0.27"), ("0.51", "0.40"), (), ("0.51", "0.39"), (), ()],
        "Religious fractionalization": [
            ("-0.29", "0.26"), ("-0.24", "0.24"), ("0.10", "0.42"), (), ("0.22", "0.44"), (), ()],
        "Oil exporter": [
            ("0.02", "0.21"), ("0.05", "0.21"), ("-0.16", "0.20"), (), ("-0.10", "0.22"), (), ()],
        "Log mountainous": [
            ("0.077", "0.041"), ("0.076", "0.039"), ("0.057", "0.060"), (), ("0.060", "0.058"),
            (), ()],
        "Log population, t-1": [
            ("0.080", "0.051"), ("0.068", "0.051"), ("0.182", "0.086"), (), ("0.159", "0.093"),
            (), ()],
        "R-squared": [
            (), ("0.13",), ("0.53",), ("0.71",), (), (), ()],
        "Root mean square error": [
            (), ("0.42",), ("0.31",), ("0.25",), ("0.36",), ("0.32",), ("0.24",)],
        "Observations": [
            ("743",), ("743",), ("743",), ("743",), ("743",), ("743",), ("743",)],
    },
    "Table 5: interactions, 2SLS": {
        "Growth, t": [
            ("-1.20", "1.43"), ("0.92", "2.62"), ("-9.9", "22.9"), ("-0.99", "1.26"),
            ("-1.85", "1.81")],
        "Growth, t-1": [
            ("-2.86", "1.46"), ("-3.01", "1.70"), ("-6.4", "6.1"), ("-2.37", "1.04"),
            ("-2.97", "1.39")],
        "Growth, t, interacted": [
            ("0.01", "0.21"), ("-1.98", "2.70"), ("12.1", "30.1"), ("-2.8", "6.9"),
            ("0.39", "0.83")],
        "Growth, t-1, interacted": [
            ("-0.10", "0.16"), ("0.58", "1.09"), ("5.1", "8.1"), ("3.2", "3.1"),
            ("0.23", "0.62")],
        "Root mean square error": [
            ("0.33",), ("0.34",), ("0.41",), ("0.32",), ("0.32",)],
        "Observations": [
            ("743",), ("743",), ("743",), ("743",), ("743",)],
    },
}

RAIN = {"GPCP_g": "Rainfall growth, t", "GPCP_g_l": "Rainfall growth, t-1"}
GROWTH = {"gdp_g": "Growth, t", "gdp_g_l": "Growth, t-1"}
COUNTRY = {
    "y_0": "Log GDP per capita, 1979", "polity2l": "Democracy, t-1",
    "ethfrac": "Ethnolinguistic fractionalization", "relfrac": "Religious fractionalization",
    "Oil": "Oil exporter", "lmtnest": "Log mountainous", "lpopl1": "Log population, t-1",
}
TRENDS = "C(ccode):trend"
EFFECTS = f"C(ccode) + {TRENDS}"
CONTROLS = " + ".join(COUNTRY)


def download(url, sha256):
    with urlopen(url, timeout=60) as response:
        raw = response.read()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise RuntimeError(f"{url} is not the file this script expects.")
    return raw


def load_data():
    df = pd.read_stata(io.BytesIO(download(DATA_URL, DATA_SHA256)), convert_dates=False,
                       convert_categoricals=False)
    df["trend"] = df["year"] - 1978
    return df


def cells(fit, terms):
    out = {row: (fit.coefficients[t], fit.std_errors[t])
           for t, row in terms.items() if t in fit.coefficients}
    return {**out, "Root mean square error": (fit.rsd,), "Observations": (fit.nobs,)}


def ols(df, y, regressors, more, terms):
    rhs = " + ".join([*regressors, *filter(None, [more])])
    fit = vm.ols(f"{y} ~ {rhs}", data=df, cluster="ccode")
    return fit, {**cells(fit, terms), "R-squared": (fit.r_squared,)}


def iv(df, y, exog, terms, interaction=None):
    endogenous, instruments = [*GROWTH], [*RAIN]
    if interaction:
        df = df.assign(**{f"{v}_x": df[v] * df[interaction] for v in (*GROWTH, *RAIN)})
        endogenous += [f"{v}_x" for v in GROWTH]
        instruments += [f"{v}_x" for v in RAIN]
    fit = vm.iv(f"{y} ~ {exog} | {' + '.join(endogenous)} ~ {' + '.join(instruments)}",
                data=df, cluster="ccode", convention="r")
    return fit, cells(fit, terms)


def probit(df):
    """Marginal effects at the mean, as Stata's dprobit."""
    fit = vm.probit(f"any_prio ~ {' + '.join(GROWTH)} + {CONTROLS} + trend", data=df,
                    cluster="ccode")
    effects = fit.margins(at="mean", dummy=True).set_index("term")
    terms = {**GROWTH, **COUNTRY}
    return {**{row: (effects.estimate[t], effects.std_error[t]) for t, row in terms.items()},
            "Observations": (fit.nobs,)}


def all_columns(df):
    rain = {**RAIN, **COUNTRY, "GPCP_g_fl": "Rainfall growth, t+1",
            "tot_100_g": "Terms of trade growth, t"}
    table_2 = [ols(df, "gdp_g", regressors, more, rain)[1] for regressors, more in (
        (RAIN, ""), (RAIN, f"{CONTROLS} + {TRENDS}"), (RAIN, EFFECTS),
        ((*RAIN, "GPCP_g_fl"), EFFECTS), ((*RAIN, "tot_100_g"), EFFECTS))]
    table_3 = [ols(df, y, RAIN, EFFECTS, RAIN)[1] for y in ("any_prio", "war_prio")]

    terms = {**GROWTH, **COUNTRY}
    least_squares = [ols(df, "any_prio", GROWTH, more, terms) for more in (
        f"{CONTROLS} + trend", f"{CONTROLS} + {TRENDS}", EFFECTS)]
    two_stage = [iv(df, "any_prio", f"{CONTROLS} + {TRENDS}", terms),
                 iv(df, "any_prio", EFFECTS, terms), iv(df, "war_prio", EFFECTS, terms)]
    table_4 = [probit(df), *(c for _, c in least_squares + two_stage)]

    terms = {**GROWTH, "gdp_g_x": "Growth, t, interacted", "gdp_g_l_x": "Growth, t-1, interacted"}
    table_5 = [iv(df, "any_prio", EFFECTS, terms, interaction)[1]
               for interaction in ("polity2l", "y_0", "ethfrac", "Oil", "lmtnest")]
    return [table_2, table_3, table_4, table_5], [f for f, _ in least_squares + two_stage]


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
    """Table 4, columns (2) to (7), as a reader would put it in a paper."""
    table = vm.etable(fits, names=[f"({c})" for c in range(2, 8)], keep=[*GROWTH, *COUNTRY],
                      labels={**GROWTH, **COUNTRY}, digits=2, stats=("nobs",))
    save_table(table, Path(__file__).resolve().parent / "results" / "table4.tex",
               "Economic growth and civil conflict (Table 4)", "tab:mss4")


def save_table(table, path, caption, label):
    """Write a vm.etable table as LaTeX (path) and as Word (same name, .docx)."""
    path.write_text(table.to_latex(caption=caption, label=label) + "\n", encoding="utf-8")
    table.to_docx(path.with_suffix(".docx"), caption=caption)


def main():
    tables, fits = all_columns(load_data())
    estimates = {(name, row, c): values for name, columns in zip(PUBLISHED, tables)
                 for c, column in enumerate(columns, start=1) for row, values in column.items()}
    notes = [
        "Table 2 columns: (1) no controls; (2) country controls and trends by country; (3)-(5) "
        "country effects and trends.", "",
        "Table 3 columns: (1) conflicts with 25 deaths a year or more; (2) 1,000 or more.", "",
        "Table 4 columns: (1) probit, marginal effects at the mean; (2)-(4) OLS; (5)-(7) 2SLS "
        "with rainfall growth as the instruments; (7) at least 1,000 deaths.", "",
        "Table 5 interacts growth with (1) democracy; (2) income in 1979; (3) ethnolinguistic "
        "fractionalization; (4) oil exporters; (5) mountainous terrain. Standard errors allow "
        "for correlation within countries."]
    write_results(PUBLISHED, estimates, notes)
    manuscript_tables(fits)


if __name__ == "__main__":
    main()
