# /// script
# requires-python = ">=3.10"
# dependencies = ["verimetrics>=2.3.0,<3", "python-docx"]
# ///
"""Replicate Tables 1, 2, 3, 5 and 6 of Nunn & Wantchekon (2011) with verimetrics.

"The Slave Trade and the Origins of Mistrust in Africa", American Economic Review
101(7), 3221-3252.

Do Africans whose ancestors were heavily raided during the slave trades trust others
less today?

Run:  uv run replicate.py
It downloads the data, runs the regressions, compares each number with the
printed one, and writes results/tables.md and results/comparison.csv.
"""
import hashlib
import io
import warnings
import zipfile
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from urllib.request import urlopen

import pandas as pd

import verimetrics as vm

# The authors' replication package, from a pinned copy.
DATA_URL = (
    "https://raw.githubusercontent.com/UW-CSSS-564/nunn_wantchekon_2011_replication/"
    "c24139d3161b1efcec68d082d9d0af326fd03e22/downloads/20090252_data.zip"
)
DATA_SHA256 = "9140be5be4399be0cf5b540a9a5e4690368974f42722cb86ccb030d0acff5857"
DATA_FILE = "NUNN_WANTCHEKON_AER_2011_REPLICATION_FILES/Nunn_Wantchekon_AER_2011.dta"

# Printed in the paper: (coefficient, standard error), or a single number.
PUBLISHED = {
    "Table 1: trust of neighbors, six measures of slave exports": {
        "Slave exports": [
            ("-0.00068", "0.00014"), ("-0.019", "0.005"), ("-0.531", "0.147"),
            ("-0.037", "0.014"), ("-0.159", "0.034"), ("-0.743", "0.187")],
        "Clustered by ethnicity and district": [
            ("0.00015",), ("0.005",), ("0.147",), ("0.014",), ("0.034",), ("0.187",)],
        "Observations": [
            ("20,027",), ("20,027",), ("17,644",), ("20,027",), ("20,027",), ("17,644",)],
        "Ethnicities": [
            ("185",), ("185",), ("157",), ("185",), ("185",), ("157",)],
        "Districts": [
            ("1,257",), ("1,257",), ("1,214",), ("1,257",), ("1,257",), ("1,214",)],
        "R-squared": [
            ("0.16",), ("0.16",), ("0.15",), ("0.15",), ("0.16",), ("0.15",)],
    },
    "Table 2: five measures of trust": {
        "Slave exports": [
            ("-0.133", "0.037"), ("-0.159", "0.034"), ("-0.111", "0.021"), ("-0.144", "0.032"),
            ("-0.097", "0.028")],
        "Observations": [
            ("20,062",), ("20,027",), ("19,733",), ("19,952",), ("19,765",)],
        "Ethnicities": [
            ("185",), ("185",), ("185",), ("185",), ("185",)],
        "Districts": [
            ("1,257",), ("1,257",), ("1,283",), ("1,257",), ("1,255",)],
        "R-squared": [
            ("0.13",), ("0.16",), ("0.20",), ("0.14",), ("0.11",)],
    },
    "Table 3: with colonial controls": {
        "Slave exports": [
            ("-0.178", "0.032"), ("-0.202", "0.031"), ("-0.129", "0.022"), ("-0.188", "0.033"),
            ("-0.115", "0.030")],
        "Observations": [
            ("16,709",), ("16,679",), ("15,905",), ("16,636",), ("16,473",)],
        "Ethnicities": [
            ("147",), ("147",), ("146",), ("147",), ("147",)],
        "Districts": [
            ("1,187",), ("1,187",), ("1,194",), ("1,186",), ("1,184",)],
        "R-squared": [
            ("0.13",), ("0.16",), ("0.21",), ("0.16",), ("0.12",)],
    },
    "Table 5: 2SLS, distance to the coast as the instrument": {
        "Slave exports": [
            ("-0.190", "0.067"), ("-0.245", "0.070"), ("-0.221", "0.060"), ("-0.251", "0.088"),
            ("-0.174", "0.080")],
        "R-squared": [
            ("0.13",), ("0.16",), ("0.20",), ("0.15",), ("0.12",)],
        "First stage: distance to coast": [
            ("-0.0014", "0.0003"), ("-0.0014", "0.0003"), ("-0.0014", "0.0003"),
            ("-0.0014", "0.0003"), ("-0.0014", "0.0003")],
        "Observations": [
            ("16,709",), ("16,679",), ("15,905",), ("16,636",), ("16,473",)],
        "First-stage F": [
            ("26.9",), ("26.8",), ("27.4",), ("27.1",), ("27.0",)],
        "First-stage R-squared": [
            ("0.81",), ("0.81",), ("0.81",), ("0.81",), ("0.81",)],
    },
    "Table 6: 2SLS, more controls": {
        "Slave exports": [
            ("-0.172", "0.076"), ("-0.271", "0.088"), ("-0.262", "0.075"), ("-0.254", "0.109"),
            ("-0.189", "0.103")],
        "R-squared": [
            ("0.13",), ("0.16",), ("0.20",), ("0.15",), ("0.12",)],
        "First stage: distance to coast": [
            ("-0.0015", "0.0003"), ("-0.0015", "0.0003"), ("-0.0015", "0.0003"),
            ("-0.0015", "0.0003"), ("-0.0015", "0.0003")],
        "Observations": [
            ("16,709",), ("16,679",), ("15,905",), ("16,636",), ("16,473",)],
        "First-stage F": [
            ("21.7",), ("21.6",), ("22.2",), ("21.8",), ("21.6",)],
        "First-stage R-squared": [
            ("0.81",), ("0.81",), ("0.81",), ("0.81",), ("0.81",)],
    },
}

CONTROLS = (
    "age + age2 + male + urban_dum + C(education) + C(occupation) + C(religion)"
    " + C(living_conditions) + district_ethnic_frac + frac_ethnicity_in_district + C(isocode)"
)
COLONIAL = CONTROLS + (
    " + malaria_ecology + total_missions_area + explorer_contact + railway_contact"
    " + cities_1400_dum + C(v30) + v33 + ln_init_pop_density"
)
SAHARAN = COLONIAL + " + fishing + dist_Saharan_node + dist_Saharan_line"
TRUST = ["trust_relatives", "trust_neighbors", "trust_local_council", "intra_group_trust",
         "inter_group_trust"]
MEASURES = ["exports", "export_area", "export_pop", "ln_exports", "ln_export_area",
            "ln_export_pop"]
ETHNICITY, BOTH = "murdock_name", ["murdock_name", "district"]


def download(url, sha256):
    with urlopen(url, timeout=60) as response:
        raw = response.read()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise RuntimeError(f"{url} is not the file this script expects.")
    return raw


def load_data():
    with zipfile.ZipFile(io.BytesIO(download(DATA_URL, DATA_SHA256))) as package:
        return pd.read_stata(io.BytesIO(package.read(DATA_FILE)), convert_categoricals=False)


def sizes(df, fit):
    rows = df.loc[fit.residuals.index]
    return {"Observations": (len(rows),), "Ethnicities": (rows[ETHNICITY].nunique(),),
            "Districts": (rows["district"].nunique(),)}


def ols(df, y, x, controls, cluster):
    fit = vm.ols(f"{y} ~ {x} + {controls}", data=df, cluster=cluster)
    return fit, {"Slave exports": (fit.coefficients[x], fit.std_errors[x]),
                 "R-squared": (fit.r_squared,), **sizes(df, fit)}


def table_1(df):
    for x in MEASURES:
        _, cells = ols(df, "trust_neighbors", x, CONTROLS, ETHNICITY)
        both, _ = ols(df, "trust_neighbors", x, CONTROLS, BOTH)
        yield {**cells, "Clustered by ethnicity and district": (both.std_errors[x],)}


def iv(df, y, controls):
    x, z = "ln_export_area", "distsea"
    fit = vm.iv(f"{y} ~ {controls} | {x} ~ {z}", data=df, cluster=BOTH, convention="r")
    rows = df.loc[fit.residuals.index]
    first = vm.ols(f"{x} ~ {z} + {controls}", data=rows, cluster=ETHNICITY)
    outcome = rows[y] - rows[y].mean()
    return {"Slave exports": (fit.coefficients[x], fit.std_errors[x]),
            "R-squared": (1 - (fit.residuals**2).sum() / (outcome**2).sum(),),
            "First stage: distance to coast": (first.coefficients[z], first.std_errors[z]),
            "First-stage F": ((first.coefficients[z] / first.std_errors[z]) ** 2,),
            "First-stage R-squared": (first.r_squared,), **sizes(df, fit)}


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
    """Table 2 as a reader would put it in a paper."""
    table = vm.etable(fits, names=["Relatives", "Neighbors", "Council", "Same group", "Other groups"],
                      keep=["ln_export_area"], labels={"ln_export_area": "ln(1 + exports/area)"},
                      digits=3, stats=("nobs", "r2"))
    save_table(table, Path(__file__).resolve().parent / "results" / "table2.tex",
               "The slave trade and trust (Table 2)", "tab:nw2")


def save_table(table, path, caption, label):
    """Write a vm.etable table as LaTeX (path) and as Word (same name, .docx)."""
    path.write_text(table.to_latex(caption=caption, label=label) + "\n", encoding="utf-8")
    table.to_docx(path.with_suffix(".docx"), caption=caption)


def main():
    # cgmreg, the authors' command, repairs two-way covariances too, without saying so.
    warnings.simplefilter("ignore", vm.NumericalWarning)
    warnings.simplefilter("ignore", vm.RowsDroppedWarning)
    df = load_data()
    one, two, three, five, six = PUBLISHED
    x = "ln_export_area"
    table_2 = [ols(df, y, x, CONTROLS, BOTH) for y in TRUST]
    columns = {
        one: list(table_1(df)), two: [cells for _, cells in table_2],
        three: [ols(df, y, x, COLONIAL, BOTH)[1] for y in TRUST],
        five: [iv(df, y, COLONIAL) for y in TRUST], six: [iv(df, y, SAHARAN) for y in TRUST],
    }
    estimates = {(table, row, c): values for table, cells in columns.items()
                 for c, cell in enumerate(cells, start=1) for row, values in cell.items()}
    notes = [
        "Table 1 columns measure slave exports by: (1) thousands; (2) per area; (3) per historic "
        "population; (4)-(6) the logs of one plus these. Errors in parentheses are clustered by "
        "ethnicity.", "",
        "Tables 2 to 6 use ln(1 + exports/area). Columns: trust of (1) relatives; (2) neighbors; "
        "(3) the local council; (4) people of the same ethnicity; (5) other ethnicities. Errors "
        "are clustered by ethnicity and by district."]
    write_results(PUBLISHED, estimates, notes)
    manuscript_tables([fit for fit, _ in table_2])


if __name__ == "__main__":
    main()
