"""Two-way clustered errors, against R fixest 0.13 and sums over one-way ones."""

from __future__ import annotations

import numpy as np
import numpy.testing as npt
import pandas as pd
import pytest

import verimetrics as vm


@pytest.fixture(scope="module")
def df():
    rng = np.random.default_rng(0)
    n = 3000
    d = pd.DataFrame({"g": rng.integers(0, 40, n), "h": rng.integers(0, 300, n),
                      "x": rng.normal(size=n), "id": rng.integers(0, 50, n)})
    d["x"] += rng.normal(size=40)[d.g] + rng.normal(size=300)[d.h]
    d["y"] = (d.x + rng.normal(size=40)[d.g] + rng.normal(size=300)[d.h] + rng.normal(size=n))
    d["z"] = d.x + rng.normal(size=n)
    return d.assign(gh=d.g * 1000 + d.h)


def test_fixest(df):
    """feols(y ~ x, cluster = ~ g + h), and the same with | id."""
    r = vm.ols("y ~ x", df, cluster=["g", "h"])
    npt.assert_allclose(r.std_errors["x"], 0.05956647046, rtol=1e-9)
    npt.assert_allclose(r.p_values["Intercept"], 4.285012415e-01, rtol=1e-8)
    npt.assert_allclose(r.conf_int.loc["x"], [0.8558794327, 1.0968485506], rtol=1e-9)
    r = vm.fe("y ~ x", df, entity="id", cluster=["g", "h"])
    npt.assert_allclose(r.std_errors["x"], 0.05910367, rtol=1e-6)


def test_iv_is_the_sum_of_one_way_covariances(df):
    def V(c):
        return vm.iv("y ~ 1 | x ~ z", df, cluster=c, convention="r").vcov()

    npt.assert_allclose(V(["g", "h"]), V("g") + V("h") - V("gh"), rtol=1e-9)
    with pytest.raises(NotImplementedError, match="two with entity"):
        vm.iv("y ~ 1 | x ~ z", df, cluster=["g", "h"], entity="id")


def test_negative_eigenvalues_are_repaired():
    """Few clusters and many regressors: no NaN, and a covariance that is one."""
    rng = np.random.default_rng(4)
    d = pd.DataFrame(rng.normal(size=(60, 12)), columns=[f"x{i}" for i in range(12)])
    d["y"], d["g"], d["h"] = rng.normal(size=60), rng.integers(0, 5, 60), rng.integers(0, 6, 60)
    with pytest.warns(vm.NumericalWarning, match="negative eigenvalues"):
        r = vm.ols("y ~ " + " + ".join(f"x{i}" for i in range(12)), d, cluster=["g", "h"])
    assert np.isfinite(r.std_errors).all()
    assert np.linalg.eigvalsh(r.vcov())[0] > -1e-10


def test_nls_equals_ols(df):
    """A linear model through nls(), with clusters named by strings."""
    d = df.assign(name="c" + df.g.astype(str))
    for c in ("name", ["name", "h"]):
        a = vm.nls("y ~ b0 + b1 * x", d, {"b0": 0.0, "b1": 1.0}, cluster=c)
        b = vm.ols("y ~ x", d, cluster=c)
        npt.assert_allclose(a.std_errors.to_numpy(), b.std_errors.to_numpy(), rtol=1e-5)
