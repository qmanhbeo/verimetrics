"""Weighted negative binomial, Stata convention: the standard errors are the
inverse observed information of the weighted log-likelihood. The R
comparisons on the same data are in ``tests/r/tests/test_r_nbreg_pooled.py``.
"""

from __future__ import annotations

import numpy.testing as npt
import pandas as pd

import verimetrics as vm

WDF = pd.read_csv("tests/r/fixtures/inputs/nbreg_weights_input.csv")


def test_weighted_nb2_stata_oim_is_the_weighted_hessian():
    """convention="stata": the beta block of the inverse observed information of
    the weighted log-likelihood in (beta, ln alpha), here by finite differences."""
    import numpy as np
    from scipy.special import gammaln

    r = vm.nbreg("y ~ x1 + x2 + x4", data=WDF, weights="w", dispersion="const",
                 vcov="iid", convention="stata")
    X = np.column_stack([np.ones(len(WDF)), WDF[["x1", "x2", "x4"]].to_numpy()])
    y, w = WDF["y"].to_numpy(float), WDF["w"].to_numpy(float)

    def loglik(p):
        mu, a = np.exp(X @ p[:4]), np.exp(-p[4])  # a = 1/alpha
        return np.sum(w * (a * np.log(a / (a + mu)) + y * np.log(mu / (a + mu))
                           + gammaln(y + a) - gammaln(a) - gammaln(y + 1)))

    p0 = np.r_[r.coefficients.to_numpy(), np.log(r.alpha())]
    h, k = 1e-4, len(p0)
    H = np.empty((k, k))
    for i in range(k):
        for j in range(k):
            ei, ej = np.eye(k)[i] * h, np.eye(k)[j] * h
            H[i, j] = (loglik(p0 + ei + ej) - loglik(p0 + ei - ej)
                       - loglik(p0 - ei + ej) + loglik(p0 - ei - ej)) / (4 * h * h)
    se = np.sqrt(np.diag(np.linalg.inv(-H))[:4])
    npt.assert_allclose(r.std_errors.to_numpy(), se, rtol=0, atol=1e-6)
