"""Clustered errors of logit, probit, ologit and oprobit; marginal effects at the mean.

R references: sandwich::vcovCL(m, g, type = "HC0") on glm(binomial("logit")) and
MASS::polr.  For probit glm uses the expected information and Stata the observed one,
so that reference is the definition.
"""

from __future__ import annotations

import numpy as np
import numpy.testing as npt
import pandas as pd
import pytest
from scipy.stats import norm

import verimetrics as vm


@pytest.fixture(scope="module")
def df():
    rng = np.random.default_rng(0)
    n = 1500
    g = rng.integers(0, 40, n)
    u = rng.normal(size=40)[g]
    d = pd.DataFrame({"g": g, "x": rng.normal(size=n) + u, "z": rng.normal(size=n)})
    e = 0.5 * d.x - 0.3 * d.z + rng.logistic(size=n) + 0.5 * rng.normal(size=40)[g]
    return d.assign(b=(e > 0) * 1, o=pd.cut(e, [-99, -1, 1, 99], labels=False),
                    name="c" + d.g.astype(str))


@pytest.mark.parametrize("est,y,se,tol", [
    (vm.logit, "b", [0.0381137496908, 0.0482397213499], 1e-8),
    (vm.ologit, "o", [0.0378076769792, 0.0483671441801], 1e-6),  # polr stops early
    (vm.oprobit, "o", [0.0226349318086, 0.0289770711529], 1e-6),
])
def test_r(df, est, y, se, tol):
    r = est(f"{y} ~ x + z", df, cluster="g")
    npt.assert_allclose(r.std_errors[["x", "z"]], se, atol=tol)
    npt.assert_allclose(est(f"{y} ~ x + z", df, cluster="name").std_errors, r.std_errors)
    assert "g" in r.vcov_label
    with pytest.raises(vm.DataError, match="nowhere"):
        est(f"{y} ~ x + z", df, cluster="nowhere")


def test_probit_from_its_definition(df):
    r = vm.probit("b ~ x + z", df, cluster="g")
    X = np.column_stack([np.ones(len(df)), df.x, df.z])
    eta = X @ r.coefficients.to_numpy()
    sign = 2 * df.b.to_numpy() - 1
    lam = sign * norm.pdf(eta) / norm.cdf(sign * eta)
    bread = np.linalg.inv((X * (lam * (lam + eta))[:, None]).T @ X)
    sums = pd.DataFrame(X * lam[:, None]).groupby(df.g).sum().to_numpy()
    npt.assert_allclose(r.vcov(), 40 / 39 * bread @ sums.T @ sums @ bread, rtol=1e-6)


def test_marginal_effects_at_the_mean(df):
    d = df.assign(z=(df.z > 0) * 1)
    r = vm.probit("b ~ x + z", d, cluster="g")
    b = r.coefficients
    at_mean = b["Intercept"] + b["x"] * d.x.mean() + b["z"] * d.z.mean()
    m = r.margins(at="mean", dummy=True).set_index("term").estimate
    npt.assert_allclose(m["x"], norm.pdf(at_mean) * b["x"], rtol=1e-8)
    base = b["Intercept"] + b["x"] * d.x.mean()
    npt.assert_allclose(m["z"], norm.cdf(base + b["z"]) - norm.cdf(base), rtol=1e-8)
    with pytest.raises(vm.SpecificationError, match="overall"):
        r.margins(at="median")
