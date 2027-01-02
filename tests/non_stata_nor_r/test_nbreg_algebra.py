"""nbreg(): derivatives, absorbed effects and covariances against their definitions."""

from __future__ import annotations

import importlib
import time

import numpy as np
import numpy.testing as npt
import pandas as pd
import pytest

import verimetrics as vm

nb = importlib.import_module("verimetrics.models.limited.nbreg")


@pytest.fixture(scope="module")
def df():
    rng = np.random.default_rng(5)
    n = 1200
    d = pd.DataFrame({"id": np.repeat(range(60), 20), "t": np.tile(range(20), 60)})
    a = 0.5 * rng.normal(size=60)
    d["x1"] = rng.normal(size=n) + a[d.id]
    d["x2"] = rng.normal(size=n)
    d["g"] = rng.integers(0, 25, n)
    d["y"] = rng.poisson(np.exp(0.5 + 0.4 * d.x1 - 0.3 * d.x2 + a[d.id]) * rng.gamma(2, 0.5, n))
    d["w"] = rng.uniform(0.5, 2, n)
    return d


@pytest.mark.parametrize("family", ["nb2", "nb1"])
def test_derivatives(family):
    y, eta, aux = np.array([0.0, 1, 2, 7, 30]), np.array([-1.0, 0.3, 1, 2, 2.5]), -0.4

    def ll(e, a):
        return np.array([
            nb._nb_loglik(y[[i]], np.exp(e[[i]]), float(np.exp(a)), family) for i in range(5)])

    q, h = nb._parts(y, np.exp(eta), aux, family), 1e-5
    npt.assert_allclose(q.s_eta, (ll(eta + h, aux) - ll(eta - h, aux)) / (2 * h), atol=1e-7)
    npt.assert_allclose(q.s_aux, (ll(eta, aux + h) - ll(eta, aux - h)) / (2 * h), atol=1e-7)
    up, dn = nb._parts(y, np.exp(eta + h), aux, family), nb._parts(y, np.exp(eta - h), aux, family)
    npt.assert_allclose(q.h_eta, -(up.s_eta - dn.s_eta) / (2 * h), atol=1e-7)
    npt.assert_allclose(q.h_cross, -(up.s_aux - dn.s_aux) / (2 * h), atol=1e-7)
    up, dn = nb._parts(y, np.exp(eta), aux + h, family), nb._parts(y, np.exp(eta), aux - h, family)
    npt.assert_allclose(q.h_aux, -(up.s_aux - dn.s_aux) / (2 * h), atol=1e-7)


@pytest.mark.parametrize("kw", [
    {"vcov": "iid"}, {"vcov": "HC0"}, {"vcov": "HC1"}, {"cluster": "g"}, {"cluster": "id"},
    {"cluster": ["g", "t"]}, {"vcov": "HC1", "weights": "w"},
], ids=str)
def test_absorbed_effects_equal_dummies(df, kw):
    absorbed = vm.nbreg("y ~ x1 + x2", df, fixed_effects=["id"], **kw)
    dummies = vm.nbreg("y ~ x1 + x2 + C(id)", df, **kw)
    names = ["x1", "x2"]
    npt.assert_allclose(absorbed.coefficients, dummies.coefficients[names], rtol=1e-7)
    npt.assert_allclose(absorbed.vcov(), dummies.vcov().loc[names, names], rtol=1e-6)
    npt.assert_allclose(absorbed.alpha(), dummies.alpha(), rtol=1e-6)


def test_fixest_fenegbin(df):
    """fixest 0.13: fenegbin(y ~ x1 + x2 | id), vcov = 'iid', and pooled."""
    r = vm.nbreg("y ~ x1 + x2", df, fixed_effects=["id"], vcov="iid", convention="r")
    npt.assert_allclose(r.coefficients, [0.3630737312, -0.2598513114], atol=1e-8)
    npt.assert_allclose(r.std_errors, [0.033718769, 0.031302385], atol=1e-7)


def test_two_way_clusters(df):
    def V(c):
        return vm.nbreg("y ~ x1 + x2", df, cluster=c).vcov().to_numpy()

    both = df.assign(gt=df.g * 100 + df.t)
    sizes = {c: both[c].nunique() for c in ("g", "t", "gt")}
    raw = {c: vm.nbreg("y ~ x1 + x2", both, cluster=c).vcov().to_numpy()
           * (sizes[c] - 1) / sizes[c] for c in sizes}
    npt.assert_allclose(V(["g", "t"]), (raw["g"] + raw["t"] - raw["gt"]) * 20 / 19, rtol=1e-9)


def test_nb1_recovers_its_model():
    rng = np.random.default_rng(0)
    x = rng.normal(size=20_000)
    mu = np.exp(1 + 0.5 * x)
    d = pd.DataFrame({"x": x, "y": rng.poisson(rng.gamma(mu / 1.5, 1.5))})
    r = vm.nbreg("y ~ x", d, dispersion="nb1")
    npt.assert_allclose([*r.coefficients, r.alpha()], [1, 0.5, 1.5], atol=0.05)
    npt.assert_allclose(
        vm.nbreg("y ~ x", d, dispersion="mean").coefficients, r.coefficients, rtol=1e-12)
    with pytest.raises(NotImplementedError, match="NB2 only"):
        vm.nbreg("y ~ x", d.assign(f=d.y % 3), dispersion="nb1", fixed_effects=["f"])


def test_many_dummies_is_fast(df):
    start = time.time()
    vm.nbreg("y ~ x1 + x2 + C(id) + C(t)", df, cluster="id")
    assert time.time() - start < 5


@pytest.mark.parametrize("est,kw", [
    (vm.nbreg, {}), (vm.nbreg, {"fixed_effects": ["id"]}), (vm.poisson, {"fixed_effects": ["id"]}),
])
def test_formula_terms(df, est, kw):
    d = df.assign(lw=np.log(df.w), sq=df.x1**2, xw=df.x1 * df.x2)
    a = est("y ~ x1 + np.log(w) + I(x1**2) + x1:x2", d, cluster="id", **kw)
    b = est("y ~ x1 + lw + sq + xw", d, cluster="id", **kw)
    names = ["x1", "np.log(w)", "I(x1 ** 2)", "x1:x2"]
    npt.assert_allclose(a.coefficients[names], b.coefficients[["x1", "lw", "sq", "xw"]], rtol=1e-8)
    npt.assert_allclose(a.std_errors[names], b.std_errors[["x1", "lw", "sq", "xw"]], rtol=1e-7)


def test_no_overdispersion():
    """Less variance than Poisson: alpha goes to its floor, beta to the Poisson fit."""
    rng = np.random.default_rng(1)
    d = pd.DataFrame({"x": rng.normal(size=500), "one": 1})
    d["y"] = np.round(np.exp(1 + 0.2 * d.x))
    r = vm.nbreg("y ~ x", d)
    p = vm.poisson("y ~ x", d, fixed_effects=["one"])
    npt.assert_allclose(r.coefficients["x"], p.coefficients["x"], rtol=1e-5)
    assert r.alpha() < 1e-6 and np.isfinite(r.std_errors).all()
