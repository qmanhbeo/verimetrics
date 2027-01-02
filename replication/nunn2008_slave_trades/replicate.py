# /// script
# requires-python = ">=3.10"
# dependencies = ["verimetrics>=2.1.0,<3", "python-docx"]
# ///
"""Replicate Tables III, IV and A.2 of Nunn (2008) with verimetrics.

"The Long-Term Effects of Africa's Slave Trades", Quarterly Journal of Economics
123(1), 139-176.

Are the African countries that lost most people to the slave trades poorer today?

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

# The author's data, from a pinned copy.
DATA_URL = (
    "https://raw.githubusercontent.com/abdikhaliq-jama/econ-replication-project/"
    "463917bbc6756c8df48879f8e22d8b88947ade3f/slave_trade_QJE.dta"
)
DATA_SHA256 = "e57ac037ad1b25495f6d8279a5f20d55b80c7a0d80c44eefa521371d2d28b794"

# Printed in the paper: (coefficient, standard error), or a single number.
PUBLISHED = {
    "Table III: OLS, log income in 2000": {
        "ln(exports/area)": [
            ("-0.112", "0.024"), ("-0.076", "0.029"), ("-0.108", "0.037"), ("-0.085", "0.035"),
            ("-0.103", "0.034"), ("-0.128", "0.034")],
        "Distance from equator": [
            (), ("0.016", "0.017"), ("-0.005", "0.020"), ("0.019", "0.018"), ("0.023", "0.017"),
            ("0.006", "0.017")],
        "Longitude": [
            (), ("0.001", "0.005"), ("-0.007", "0.006"), ("-0.004", "0.006"),
            ("-0.004", "0.005"), ("-0.009", "0.006")],
        "Lowest monthly rainfall": [
            (), ("-0.001", "0.007"), ("0.008", "0.008"), ("0.0001", "0.007"),
            ("-0.001", "0.006"), ("-0.002", "0.008")],
        "Avg max humidity": [
            (), ("0.009", "0.012"), ("0.008", "0.012"), ("0.009", "0.012"), ("0.015", "0.011"),
            ("0.013", "0.010")],
        "Avg min temperature": [
            (), ("-0.019", "0.028"), ("-0.039", "0.028"), ("-0.005", "0.027"),
            ("-0.015", "0.026"), ("-0.037", "0.025")],
        "ln(coastline/area)": [
            (), ("0.085", "0.039"), ("0.092", "0.042"), ("0.095", "0.042"), ("0.082", "0.040"),
            ("0.083", "0.037")],
        "Island indicator": [
            (), (), (), ("-0.398", "0.529"), ("-0.150", "0.516"), ()],
        "Percent Islamic": [
            (), (), (), ("-0.008", "0.003"), ("-0.006", "0.003"), ("-0.003", "0.003")],
        "French legal origin": [
            (), (), (), ("0.755", "0.503"), ("0.643", "0.470"), ("-0.141", "0.734")],
        "North Africa indicator": [
            (), (), (), ("0.382", "0.484"), ("-0.304", "0.517"), ()],
        "ln(gold prod/pop)": [
            (), (), (), (), ("0.011", "0.017"), ("0.014", "0.015")],
        "ln(oil prod/pop)": [
            (), (), (), (), ("0.078", "0.027"), ("0.088", "0.025")],
        "ln(diamond prod/pop)": [
            (), (), (), (), ("-0.039", "0.043"), ("-0.048", "0.041")],
        "Observations": [
            ("52",), ("52",), ("42",), ("52",), ("52",), ("42",)],
        "R-squared": [
            ("0.51",), ("0.60",), ("0.63",), ("0.71",), ("0.77",), ("0.80",)],
    },
    "Table IV: 2SLS, second stage": {
        "ln(exports/area)": [
            ("-0.208", "0.053"), ("-0.201", "0.047"), ("-0.286", "0.153"), ("-0.248", "0.071")],
        "F-statistic": [
            ("15.4",), ("4.32",), ("1.73",), ("2.17",)],
        "Observations": [
            ("52",), ("52",), ("52",), ("42",)],
        "Hausman test, p-value": [
            ("0.02",), ("0.01",), ("0.02",), ("0.04",)],
        "Sargan test, p-value": [
            ("0.18",), ("0.30",), ("0.65",), ("0.51",)],
    },
    "Table IV: first stage, slave exports": {
        "Atlantic distance": [
            ("-1.31", "0.357"), ("-1.74", "0.425"), ("-1.32", "0.761"), ("-1.69", "0.680")],
        "Indian distance": [
            ("-1.10", "0.380"), ("-1.43", "0.531"), ("-1.08", "0.697"), ("-1.57", "0.801")],
        "Saharan distance": [
            ("-2.43", "0.823"), ("-3.00", "1.05"), ("-1.14", "1.59"), ("-4.08", "1.55")],
        "Red Sea distance": [
            ("-0.002", "0.710"), ("-0.152", "0.813"), ("-1.22", "1.82"), ("2.13", "2.40")],
        "F-statistic": [
            ("4.55",), ("2.38",), ("1.82",), ("4.01",)],
    },
    "Table A.2: robustness": {
        "Exports by population": [
            ("-0.103", "0.035"), ("0.77",)],
        "Without countries with no exports": [
            ("-0.104", "0.041"), ("0.84",)],
        "Without North Africa, islands, GNQ, LSO, SWZ, ZAF": [
            ("-0.140", "0.040"), ("0.70",)],
        "Region effects": [
            ("-0.099", "0.036"), ("0.80",)],
    },
}

NAMES = {
    "exports": "ln(exports/area)", "abs_latitude": "Distance from equator",
    "longitude": "Longitude", "rain_min": "Lowest monthly rainfall",
    "humid_max": "Avg max humidity", "low_temp": "Avg min temperature",
    "ln_coastline_area": "ln(coastline/area)", "island_dum": "Island indicator",
    "islam": "Percent Islamic", "legor_fr": "French legal origin",
    "region_n": "North Africa indicator", "ln_avg_gold_pop": "ln(gold prod/pop)",
    "ln_avg_oil_pop": "ln(oil prod/pop)", "ln_avg_all_diamonds_pop": "ln(diamond prod/pop)",
}
GEOGRAPHY = ["abs_latitude", "longitude", "rain_min", "humid_max", "low_temp", "ln_coastline_area"]
SOCIETY = ["island_dum", "islam", "legor_fr", "region_n"]
RESOURCES = ["ln_avg_gold_pop", "ln_avg_oil_pop", "ln_avg_all_diamonds_pop"]
DISTANCES = {
    "atlantic_distance_minimum": "Atlantic distance", "indian_distance_minimum": "Indian distance",
    "saharan_distance_minimum": "Saharan distance", "red_sea_distance_minimum": "Red Sea distance",
}


def download(url, sha256):
    with urlopen(url, timeout=60) as response:
        raw = response.read()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise RuntimeError(f"{url} is not the file this script expects.")
    return raw


def load_data():
    df = pd.read_stata(io.BytesIO(download(DATA_URL, DATA_SHA256)))
    colonizers = [f"colony{i}" for i in range(8)]
    df["colonizer"] = df[colonizers].to_numpy().argmax(axis=1)
    return df.rename(columns={"ln_maddison_pcgdp2000": "income", "ln_export_area": "exports"})


def ols(df, controls=(), exports="exports"):
    terms = " + ".join([exports, "C(colonizer)", *controls])
    return vm.ols(f"income ~ {terms}", data=df, vcov="iid")


def table_3(table, df, mainland):
    full = GEOGRAPHY + SOCIETY
    fits = [ols(df), ols(df, GEOGRAPHY), ols(mainland, GEOGRAPHY), ols(df, full),
            ols(df, full + RESOURCES), ols(mainland, full + RESOURCES)]
    out = {}
    for c, fit in enumerate(fits, start=1):
        for term, row in NAMES.items():
            if term in fit.coefficients:
                out[table, row, c] = (fit.coefficients[term], fit.std_errors[term])
        out[table, "Observations", c] = (fit.nobs,)
        out[table, "R-squared", c] = (fit.r_squared,)
    return out, fits


def hausman(df, exog, first_stage):
    """Wu and Hausman's test: do the first-stage residuals matter in the OLS equation?"""
    fit = vm.ols(f"income ~ {exog} + exports + residual",
                 data=df.assign(residual=first_stage.residuals), vcov="iid")
    return fit.p_values["residual"]


def table_4(second, first, df, mainland):
    out = {}
    instruments = " + ".join(DISTANCES)
    for c, (data, controls) in enumerate((
            (df, ["1"]), (df, ["C(colonizer)"]), (df, ["C(colonizer)", *GEOGRAPHY]),
            (mainland, ["C(colonizer)", *GEOGRAPHY])), start=1):
        exog = " + ".join(controls)
        iv = vm.iv(f"income ~ {exog} | exports ~ {instruments}", data=data, vcov="iid",
                   convention="r")
        fs = vm.ols(f"exports ~ {exog} + {instruments}", data=data, vcov="iid")
        slopes = iv.coefficients.drop("Intercept")
        V = iv.vcov().loc[slopes.index, slopes.index]
        out[second, NAMES["exports"], c] = (iv.coefficients["exports"], iv.std_errors["exports"])
        out[second, "F-statistic", c] = (slopes @ np.linalg.solve(V, slopes) / len(slopes),)
        out[second, "Observations", c] = (iv.nobs,)
        out[second, "Hausman test, p-value", c] = (hausman(data, exog, fs),)
        out[second, "Sargan test, p-value", c] = (iv.hansen_j_p_value,)
        for term, row in DISTANCES.items():
            out[first, row, c] = (fs.coefficients[term], fs.std_errors[term])
        out[first, "F-statistic", c] = (fs.f_statistic,)
    return out


def table_a2(table, df, mainland):
    full = GEOGRAPHY + SOCIETY + RESOURCES
    regions = ["region_w", "region_c", "region_e", "region_s"]
    southern = mainland["isocode"].isin(["GNQ", "LSO", "SWZ", "ZAF"])
    fits = {
        "Exports by population": (ols(df, full, "ln_export_pop"), "ln_export_pop"),
        "Without countries with no exports": (
            ols(df[df["exports"] > df["exports"].min() + 1e-6], full), "exports"),
        "Without North Africa, islands, GNQ, LSO, SWZ, ZAF": (
            ols(mainland[~southern], full), "exports"),
        "Region effects": (ols(df, full + regions), "exports"),
    }
    out = {}
    for row, (fit, term) in fits.items():
        out[table, row, 1] = (fit.coefficients[term], fit.std_errors[term])
        out[table, row, 2] = (fit.r_squared,)
    return out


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
    """Table III as a reader would put it in a paper."""
    table = vm.etable(fits, keep=list(NAMES), labels=NAMES, digits=3, stats=("nobs", "r2"))
    save_table(table, Path(__file__).resolve().parent / "results" / "table3.tex",
               "Slave exports and income in 2000 (Table III)", "tab:nunn3")


def save_table(table, path, caption, label):
    """Write a vm.etable table as LaTeX (path) and as Word (same name, .docx)."""
    path.write_text(table.to_latex(caption=caption, label=label) + "\n", encoding="utf-8")
    table.to_docx(path.with_suffix(".docx"), caption=caption)


def main():
    df = load_data()
    mainland = df[(df["island_dum"] == 0) & (df["region_n"] == 0)]
    iii, iv_second, iv_first, a2 = PUBLISHED
    estimates, fits = table_3(iii, df, mainland)
    estimates.update(table_4(iv_second, iv_first, df, mainland))
    estimates.update(table_a2(a2, df, mainland))
    notes = [
        "Table III columns: (1) colonizer effects; (2) geography; (3) geography, without "
        "islands and North Africa; (4) all but natural resources; (5), (6) everything, (6) "
        "without islands and North Africa.", "",
        "Table IV columns: (1) no controls; (2) colonizer effects; (3), (4) also geography, (4) "
        "without islands and North Africa.", "",
        "Table A.2 columns: (1) coefficient on slave exports; (2) R-squared. All controls of "
        "Table III, column (5)."]
    write_results(PUBLISHED, estimates, notes)
    manuscript_tables(fits)


if __name__ == "__main__":
    main()
