# /// script
# requires-python = ">=3.10"
# dependencies = ["verimetrics>=2.3.0,<3", "python-docx"]
# ///
"""Replicate Tables 3 to 6 of Cheng & Hoekstra (2013) with verimetrics.

"Does Strengthening Self-Defense Law Deter Crime or Escalate Violence? Evidence from
Expansions to Castle Doctrine", Journal of Human Resources 48(3), 821-854.

Between 2000 and 2010 more than 20 American states made it easier to use lethal force
in self-defense. Did that deter burglars, or add homicides?

Run:  uv run replicate.py
It downloads the data, runs 108 regressions, compares each number with the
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

import verimetrics as vm

# The authors' data, as packaged with Scott Cunningham's Causal Inference: The Mixtape.
DATA_URL = (
    "https://raw.githubusercontent.com/scunning1975/mixtape/"
    "ca4279a87a6f0759f6b6f02841a53bdd68e27d3c/castle.dta"
)
DATA_SHA256 = "804633c161827b6c0824f86f239046386d1a8266a866f83bf5ddb2aa762a5f29"

# Printed in the paper: (coefficient, standard error). Columns add region-by-year
# effects, covariates, a pre-adoption dummy, other crime rates, and state trends.
PUBLISHED = {
    "Table 3, Panel A: log larceny rate": {
        "Castle doctrine law": [
            ("0.00300", "0.0161"), ("-0.00660", "0.0147"), ("-0.00910", "0.0139"),
            ("-0.00858", "0.0165"), ("-0.00401", "0.0128"), ("-0.00284", "0.0180"),
            ("0.00745", "0.0227"), ("0.00145", "0.0205"), ("-0.00188", "0.0210"),
            ("0.00199", "0.0230"), ("-0.00361", "0.0201"), ("-0.0137", "0.0228")],
        "0 to 2 years before": [
            (), (), (), ("0.00112", "0.0105"), (), (), (), (), (), ("0.00924", "0.0121"), (), ()],
    },
    "Table 3, Panel B: log motor vehicle theft rate": {
        "Castle doctrine law": [
            ("0.0517", "0.0563"), ("-0.0389", "0.0448"), ("-0.0252", "0.0396"),
            ("-0.0294", "0.0469"), ("-0.0165", "0.0354"), ("-0.00708", "0.0372"),
            ("0.0767", "0.0413"), ("0.0138", "0.0444"), ("0.00814", "0.0407"),
            ("0.0151", "0.0490"), ("0.00977", "0.0391"), ("-0.00373", "0.0361")],
        "0 to 2 years before": [
            (), (), (), ("-0.00896", "0.0216"), (), (), (), (), (), ("0.0165", "0.0278"), (), ()],
    },
    "Table 4, Panel A: log burglary rate": {
        "Castle doctrine law": [
            ("0.0780", "0.0255"), ("0.0290", "0.0236"), ("0.0223", "0.0223"),
            ("0.0181", "0.0265"), ("0.0327", "0.0165"), ("0.0237", "0.0207"),
            ("0.0572", "0.0272"), ("0.00961", "0.0291"), ("0.00663", "0.0268"),
            ("0.00293", "0.0330"), ("0.00683", "0.0222"), ("0.0207", "0.0259")],
        "0 to 2 years before": [
            (), (), (), ("-0.00906", "0.0133"), (), (), (), (), (), ("-0.00884", "0.0195"), (),
            ()],
    },
    "Table 4, Panel B: log robbery rate": {
        "Castle doctrine law": [
            ("0.0408", "0.0254"), ("0.0344", "0.0224"), ("0.0262", "0.0229"),
            ("0.0197", "0.0257"), ("0.0376", "0.0181"), ("0.0515", "0.0274"),
            ("0.0448", "0.0331"), ("0.0320", "0.0421"), ("0.00839", "0.0387"),
            ("0.000483", "0.0462"), ("0.00874", "0.0339"), ("0.0267", "0.0299")],
        "0 to 2 years before": [
            (), (), (), ("-0.0138", "0.0153"), (), (), (), (), (), ("-0.0189", "0.0237"), (), ()],
    },
    "Table 4, Panel C: log aggravated assault rate": {
        "Castle doctrine law": [
            ("0.0434", "0.0387"), ("0.0397", "0.0407"), ("0.0372", "0.0319"),
            ("0.0330", "0.0367"), ("0.0424", "0.0291"), ("0.0414", "0.0285"),
            ("0.0555", "0.0604"), ("0.0698", "0.0630"), ("0.0343", "0.0433"),
            ("0.0326", "0.0501"), ("0.0341", "0.0405"), ("0.0317", "0.0380")],
        "0 to 2 years before": [
            (), (), (), ("-0.00897", "0.0147"), (), (), (), (), (), ("-0.00391", "0.0249"), (),
            ()],
    },
    "Table 5, Panel A: log homicide rate, weighted": {
        "Castle doctrine law": [
            ("0.0801", "0.0342"), ("0.0946", "0.0279"), ("0.0937", "0.0290"),
            ("0.0955", "0.0367"), ("0.0985", "0.0299"), ("0.100", "0.0388")],
        "0 to 2 years before": [
            (), (), (), ("0.00398", "0.0222"), (), ()],
    },
    "Table 5, Panel B: log homicide rate, unweighted": {
        "Castle doctrine law": [
            ("0.0877", "0.0638"), ("0.0811", "0.0769"), ("0.0600", "0.0684"),
            ("0.0588", "0.0807"), ("0.0580", "0.0662"), ("0.0672", "0.0450")],
        "0 to 2 years before": [
            (), (), (), ("-0.00298", "0.0350"), (), ()],
    },
    "Table 5, Panel C: homicides, negative binomial": {
        "Castle doctrine law": [
            ("0.0565", "0.0331"), ("0.0734", "0.0305"), ("0.0879", "0.0313"),
            ("0.0854", "0.0385"), ("0.0937", "0.0302"), ("0.108", "0.0346")],
        "0 to 2 years before": [
            (), (), (), ("-0.00545", "0.0227"), (), ()],
    },
    "Table 6, Panel A: log murder rate, weighted": {
        "Castle doctrine law": [
            ("0.0906", "0.0424"), ("0.0955", "0.0389"), ("0.0916", "0.0382"),
            ("0.105", "0.0425"), ("0.0981", "0.0391"), ("0.0813", "0.0520")],
        "0 to 2 years before": [
            (), (), (), ("0.0277", "0.0309"), (), ()],
    },
    "Table 6, Panel B: log felony-type homicides, weighted": {
        "Castle doctrine law": [
            ("0.0993", "0.112"), ("0.203", "0.109"), ("0.220", "0.0907"), ("0.284", "0.103"),
            ("0.222", "0.0871"), ("0.00121", "0.0686")],
        "0 to 2 years before": [
            (), (), (), ("0.143", "0.0516"), (), ()],
    },
    "Table 6, Panel C: share of robberies with a gun, weighted": {
        "Castle doctrine law": [
            ("0.0444", "0.0145"), ("0.0218", "0.0186"), ("0.0187", "0.0153"),
            ("0.0247", "0.0167"), ("0.0183", "0.0155"), ("-0.00404", "0.0133")],
        "0 to 2 years before": [
            (), (), (), ("0.0124", "0.0101"), (), ()],
    },
    "Table 6, Panel D: justifiable homicides by citizens": {
        "Castle doctrine law": [
            ("4.328", "1.467"), ("3.370", "1.300"), ("3.200", "1.202"), ("3.374", "1.335"),
            ("3.239", "1.216"), ("0.960", "1.219")],
        "0 to 2 years before": [
            (), (), (), ("0.417", "0.709"), (), ()],
    },
    "Table 6, Panel E: the same, negative binomial": {
        "Castle doctrine law": [
            ("0.573", "0.210"), ("0.428", "0.244"), ("0.283", "0.235"), ("0.320", "0.254"),
            ("0.324", "0.228"), ()],
        "0 to 2 years before": [
            (), (), (), ("0.0862", "0.136"), (), ()],
    },
}

LAW, BEFORE = "Castle doctrine law", "0 to 2 years before"
REGION_YEARS = " + C(region):C(year)"
COVARIATES = (
    REGION_YEARS + " + l_police + unemployrt + poverty + l_income + l_prisoner"
    " + l_lagprisoner + l_exp_subsidy + l_exp_pubwelfare"
    " + blackm_15_24 + whitem_15_24 + blackm_25_44 + whitem_25_44"
)
TRENDS = " + C(sid):trend"


def download(url, sha256):
    with urlopen(url, timeout=60) as response:
        raw = response.read()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise RuntimeError(f"{url} is not the file this script expects.")
    return raw


def load_data():
    df = pd.read_stata(io.BytesIO(download(DATA_URL, DATA_SHA256)))
    df["region"] = df["northeast"] + 2 * df["midwest"] + 3 * df["south"] + 4 * df["west"]
    df["trend"] = df["year"] - 2000
    df["log_population"] = np.log(df["population"])
    df["log_felony_homicides"] = np.log(df["hc_felonywsus"].where(df["hc_felonywsus"] > 0))
    return df


def columns(other_crimes, extra=""):
    full = COVARIATES + extra
    return ["", REGION_YEARS, full, " + pre2_cdl" + full, f"{full} + {other_crimes}",
            full + TRENDS]


def least_squares(df, y, other_crimes, weights, extra=""):
    """Six columns with state and year effects, clustered by state."""
    return [vm.fe(f"{y} ~ cdl{more}", data=df, entity="sid", time="year", cluster="sid",
                  weights=weights) for more in columns(other_crimes, extra)]


def negative_binomial(df, y, other_crimes):
    """The same columns for counts, with population as the exposure."""
    return [vm.nbreg(f"{y} ~ cdl + C(year) + C(sid){more}", data=df, cluster="sid",
                     offset="log_population") for more in columns(other_crimes)]


def record(estimates, table, fits):
    for column, fit in enumerate(fits, start=1):
        for term, row in (("cdl", LAW), ("pre2_cdl", BEFORE)):
            if term in fit.coefficients:
                estimates[table, row, column] = (fit.coefficients[term], fit.std_errors[term])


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
    """Table 5, Panel A, as a reader would put it in a paper."""
    table = vm.etable(fits, keep=["cdl", "pre2_cdl"],
                      labels={"cdl": LAW, "pre2_cdl": BEFORE}, digits=4, stats=("nobs", "vcov"))
    save_table(table, Path(__file__).resolve().parent / "results" / "table5_panel_a.tex",
               "Castle doctrine laws and the log homicide rate (Table 5, Panel A)", "tab:ch5a")


def save_table(table, path, caption, label):
    """Write a vm.etable table as LaTeX (path) and as Word (same name, .docx)."""
    path.write_text(table.to_latex(caption=caption, label=label) + "\n", encoding="utf-8")
    table.to_docx(path.with_suffix(".docx"), caption=caption)


def main():
    # Region-by-year and state effects overlap with the trends and year effects.
    warnings.simplefilter("ignore", vm.CollinearityWarning)
    df = load_data()
    tables = iter(PUBLISHED)
    estimates = {}
    both = "l_larceny + l_motor"
    for y, other in (("l_larceny", "l_motor"), ("l_motor", "l_larceny"),
                     ("l_burglary", both), ("l_robbery", both), ("l_assault", both)):
        record(estimates, next(tables), least_squares(df, y, other, "popwt")
               + least_squares(df, y, other, None))
    homicide = least_squares(df, "l_homicide", both, "popwt")
    record(estimates, next(tables), homicide)
    record(estimates, next(tables), least_squares(df, "l_homicide", both, None))
    record(estimates, next(tables), negative_binomial(df, "homicide_c", both))
    for y in ("l_murder", "log_felony_homicides", "robbery_gun_r"):
        record(estimates, next(tables), least_squares(df, y, both, "popwt"))
    # A count, so from column 3 on its covariates include the log of population.
    record(estimates, next(tables),
           least_squares(df, "jhcitizen_c", both, None, extra=" + log_population"))
    record(estimates, next(tables), negative_binomial(df, "jhcitizen_c", both))

    notes = [
        "Columns: (1) state and year effects; (2) also region-by-year effects; (3) also "
        "covariates; (4) also a dummy for the two years before adoption; (5) also other crime "
        "rates, without that dummy; (6) also linear trends by state. In Tables 3 and 4, (1)-(6) "
        "weight states by population and (7)-(12) do not. Standard errors allow for "
        "correlation within states."]
    write_results(PUBLISHED, estimates, notes)
    manuscript_tables(homicide)


if __name__ == "__main__":
    main()
