"""Callaway & Sant'Anna with several treated cohorts: properties that need no
reference output. The comparisons with R ``did`` on the same data are in
``tests/r/tests/test_r_did_cs_multi.py``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

import verimetrics as vm

MULTI = pd.read_csv("tests/r/fixtures/inputs/did_cs_multi_input.csv")


def _with_covariate(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["x"] = ((out["id"] * 37) % 11) / 11.0
    return out


def test_dripw_cell_se_does_not_depend_on_other_cohorts():
    """A cell's SE is the same with or without the other cohorts in the data.

    R ``att_gt`` rescales each cell's influence function by N / N_cell, so the
    cell's standard error is the one it would have on its own units.  Earlier
    versions filled 0 outside the cell without the factor, which made the SE
    depend on how many other units the data held.
    """
    df = _with_covariate(MULTI)
    full = vm.did_cs(df, outcome="y", entity="id", time="time", cohort="g",
                     covariates=["x"], method="dripw", control_cohorts="never_treated")
    alone = vm.did_cs(df[df["g"].isin([0, 4])], outcome="y", entity="id", time="time",
                      cohort="g", covariates=["x"], method="dripw",
                      control_cohorts="never_treated")
    a = full.att_group_time.set_index(["cohort", "time"]).loc[4]
    b = alone.att_group_time.set_index(["cohort", "time"]).loc[4]
    assert np.allclose(a["att"], b["att"], atol=1e-10)
    assert np.allclose(a["se"], b["se"], atol=1e-10)


def test_bootstrap_keeps_the_point_estimate():
    """bootstrap=True changes the standard error, not the estimate.

    Earlier versions replaced the overall ATT with the mean of the bootstrap
    draws, so the reported effect moved with the seed.
    """
    kw = dict(outcome="y", entity="id", time="time", cohort="g", method="reg",
              control_cohorts="never_treated")
    plain = vm.did_cs(MULTI, **kw)
    boot = vm.did_cs(MULTI, bootstrap=True, reps=30, seed=7, **kw)
    assert boot.att == pytest.approx(plain.att, abs=1e-12)
    assert boot.att_se != pytest.approx(plain.att_se, abs=1e-12)
