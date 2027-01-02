"""Callaway & Sant'Anna with several treated cohorts, against R ``did``.

The did_cs fixtures in ``test_r_did_cs.py`` and ``test_r_did_cs_aggte.py`` have
one treated cohort, so every cell holds every unit. These cover several.

Fixture ``tests/r/fixtures/expected/did_cs_multi.json``
(``tests/r/generate-fixtures/did_cs_multi.R``): a base-R transcription of R
``did``'s ``att_gt(est_method="reg")`` and ``aggte()`` with analytic standard
errors, on 240 units in cohorts 3, 4 and 6 plus never-treated units. The same
code reproduces every point estimate printed in the did package's README for
``mpdta``.
"""

from __future__ import annotations

import pandas as pd
import pytest

import verimetrics as vm

MULTI = pd.read_csv("tests/r/fixtures/inputs/did_cs_multi_input.csv")


def _ref():
    from tests.r.r_runner import read_r

    return read_r("did_cs_multi")


CASES = {
    "never": dict(control_cohorts="never_treated"),
    "notyet": dict(control_cohorts="not_yet_treated"),
    "never_cluster": dict(control_cohorts="never_treated", cluster="cl"),
    # Period 5 removed: cohort 6 has no period g - 1, so its base is period 4.
    "never_gap": dict(control_cohorts="never_treated"),
}


def _data(case: str) -> pd.DataFrame:
    return MULTI[MULTI["time"] != 5] if case == "never_gap" else MULTI


@pytest.mark.r
@pytest.mark.parametrize("case", list(CASES))
def test_reg_cells_match_r(case):
    """ATT(g,t) and its analytic SE, est_method = "reg", against R did."""
    ref = _ref()[case]["cells"]
    assert ref
    r = vm.did_cs(_data(case), outcome="y", entity="id", time="time", cohort="g",
                  method="reg", **CASES[case])
    gt = r.att_group_time.set_index(["cohort", "time"])
    for cell in ref:
        row = gt.loc[(cell["g"], cell["t"])]
        assert abs(row["att"] - cell["att"]) < 1e-10
        assert abs(row["se"] - cell["se"]) < 1e-10


@pytest.mark.r
@pytest.mark.parametrize("case", list(CASES))
@pytest.mark.parametrize("kind", ["simple", "dynamic", "group", "calendar"])
def test_aggregations_match_r(case, kind):
    """R did::aggte: overall and per-level ATT and analytic SE.

    Earlier versions averaged cohorts equally for the overall group ATT, took
    equal weights across cells for the dripw overall ATT, and got the
    standard errors of aggregates by averaging cell variances, which ignores
    that cells share control units and that the weights are estimated.
    """
    ref = _ref()[case][kind]
    r = vm.did_cs(_data(case), outcome="y", entity="id", time="time", cohort="g",
                  method="reg", **CASES[case])
    if kind == "simple":
        assert abs(r.att - ref["att"]) < 1e-10
        assert abs(r.att_se - ref["se"]) < 1e-10
        return
    agg = r.aggte(type=kind)
    assert abs(agg.att - ref["overall_att"]) < 1e-10
    assert abs(agg.se - ref["overall_se"]) < 1e-10
    key = {"dynamic": "e", "group": "g", "calendar": "t"}[kind]
    col = {"dynamic": "lead", "group": "cohort", "calendar": "time"}[kind]
    by = agg.att_by.set_index(col)
    for level, a, s in zip(ref[key], ref["att"], ref["se"]):
        assert abs(by.loc[level, "att"] - a) < 1e-10
        assert abs(by.loc[level, "se"] - s) < 1e-10
    if kind == "dynamic":
        ev = r.event_study.set_index("lead")
        for level, a, s in zip(ref[key], ref["att"], ref["se"]):
            assert abs(ev.loc[level, "att"] - a) < 1e-10
            assert abs(ev.loc[level, "se"] - s) < 1e-10
