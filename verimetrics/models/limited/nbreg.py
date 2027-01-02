"""Negative binomial regression (``nbreg``): NB2 and NB1, pooled or NB2 with
absorbed fixed effects.  Likelihood, score and information are exact; see
``methodology/limited/nbreg.md`` for which covariance each convention reports.
"""

from __future__ import annotations

from itertools import combinations
from typing import Any, NamedTuple

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from verimetrics.core.call_capture import capture_call as _capture_call
from verimetrics.core.cov import group_sums
from verimetrics.core.convention import resolve_convention, stamp_convention
from verimetrics.core.vcov import resolve_vcov, stamp_vcov
from verimetrics._internal.collinear import check_collinear_arg, find_collinear, report_omitted, within
from verimetrics.core.meta import stamp_sample, stamp_omitted
from verimetrics._internal import errors
from verimetrics.core.results import NegBinResult
from verimetrics.core.cov_type import validate_cov_type
from verimetrics.errors import SpecificationError
from verimetrics._internal.formula import design_frame, prepare_data


# "const", "mean" and "const_stata" are the names used before 2.3.
_FAMILIES = {"nb2": "nb2", "nb1": "nb1", "const": "nb2", "mean": "nb1", "const_stata": "nb1"}


def nbreg(
    formula: str,
    data: pd.DataFrame,
    *,
    fixed_effects: list[str] | None = None,
    cluster: str | list[str] | None = None,
    vcov: str | None = None,
    dispersion: str = "nb2",
    convention: str = "stata",
    offset: str | None = None,
    weights: str | None = None,
    collinear: str = "drop",
) -> NegBinResult:
    """Estimate a negative binomial regression (NB1 / NB2).

    Maximum likelihood in the coefficients and the dispersion together.  Fixed
    effects given in ``fixed_effects=`` are absorbed, and standard errors are those
    that dummies for them would give.

    Parameters
    ----------
    formula : str
        Two-sided formula, e.g. ``"y ~ x1 + x2"``. Do **not** put the
        fixed-effect indicators in the formula; use *fixed_effects*.
    data : pd.DataFrame
        Data with all formula variables plus FE / cluster / offset columns.
    fixed_effects : list of str, optional
        Column names of N-way fixed effects to absorb. If omitted, a pooled NB
        (no FE) is estimated, matching Stata ``nbreg`` / R ``glm.nb``.
    cluster : str or list of str, optional
        Column(s) for cluster-robust (CRV1) standard errors; a list requests
        multi-way clustering. Takes precedence over *vcov*.
    vcov : str, optional
        Standard errors; the vocabulary is shared by every estimator
        and case-insensitive (see :mod:`verimetrics.core.vcov`).
        Default (``None``): HC1, or cluster-robust when *cluster* is given.
        Also ``"iid"``, ``"HC0"``–``"HC3"``, ``"cluster"``.
    dispersion : {"nb2", "nb1"}, default "nb2"
        - ``"nb2"``: ``Var = mu + alpha*mu**2``.  Stata ``nbreg``'s default
          (``dispersion(mean)``), R ``MASS::glm.nb`` and ``fixest::fenegbin``.
        - ``"nb1"``: ``Var = mu * (1 + alpha)``.  Stata ``dispersion(constant)``,
          whose ``delta`` is ``alpha`` here.  Without ``fixed_effects=`` only; put
          the effects in the formula instead.

        The names used before 2.3, ``"const"`` (NB2), ``"mean"`` and
        ``"const_stata"`` (NB1), still work.
    convention : {"stata", "r"}, default "stata"
        Small-sample convention for the reported variance (see
        :mod:`verimetrics.core.convention`).  Only rescales the cluster/robust
        variance; point estimates, deviance and log-likelihood are identical.

        - ``"stata"`` (default): ``k_adj=False, G_adj=True, k_fixef="none"``
          (ppmlhdfe-style adjustment).
        - ``"r"``: R ``fixest`` defaults, ``k_adj=True, G_adj=True``.
    offset : str, optional
        Column name of an exposure offset (log-exposure), coefficient fixed at 1.
        ``mu = exp(x'b + fe + offset)``.
    weights : str, optional
        Column name of frequency weights (applied as analytic weights).

    Returns
    -------
    NegBinResult
        Immutable result with ``.coefficients`` (log scale), ``.alpha()`` /
        ``.lnalpha()`` / ``.theta()`` overdispersion, ``.tidy()``,
        ``.summary()``, ``.margins()``, ``.predict()``, ``.vcov()``.

    Examples
    --------
    >>> import verimetrics as vm
    >>> r = vm.nbreg("y ~ x1 + x2", data=df)                      # pooled NB2
    >>> r = vm.nbreg("y ~ x1 + x2", data=df, dispersion="nb1")    # pooled NB1
    >>> r = vm.nbreg("y ~ x1 + x2", data=df, fixed_effects=["firm", "year"],
    ...              cluster="firm")                              # NB2 with FE
    """
    data = prepare_data(data, cluster)
    _cluster_eff = cluster
    vcov_token = resolve_vcov(
        vcov, estimator="nbreg()", cluster=cluster,
        accepted={"iid", "HC0", "HC1", "HC2", "HC3", "cluster"},
    )
    _internal_cov = {"iid": "nonrobust", "cluster": "HC1"}.get(vcov_token, vcov_token)
    _conv = resolve_convention(convention, estimator="nbreg()")
    result = _nbreg_fit(
        formula=formula,
        data=data,
        fixed_effects=fixed_effects,
        cluster=_cluster_eff,
        cov_type=_internal_cov,
        dispersion=dispersion,
        vcov_backend={"stata": "stata", "r": "fixest"}[_conv],
        offset=offset,
        weights=weights,
        collinear=collinear,
    )
    return stamp_sample(stamp_convention(stamp_vcov(result, vcov_token), _conv), data)


def _nbreg_fit(
    formula: str,
    data: pd.DataFrame,
    fixed_effects: list[str] | None = None,
    cluster: str | list[str] | None = None,
    cov_type: str = "HC1",
    dispersion: str = "nb2",
    vcov_backend: str = "fixest",
    offset: str | None = None,
    weights: str | None = None,
    collinear: str = "drop",
) -> NegBinResult:
    check_collinear_arg(collinear, "nbreg()")
    call = _capture_call(
        formula=formula, fixed_effects=fixed_effects, cluster=cluster,
        cov_type=cov_type, dispersion=dispersion, vcov_backend=vcov_backend,
        offset=offset, weights=weights,
    )

    if vcov_backend not in ("fixest", "stata"):
        raise SpecificationError(
            f"vcov_backend must be 'fixest' or 'stata', got {vcov_backend!r}."
        )
    cov_type = validate_cov_type(
        cov_type,
        accepted={"nonrobust", "HC0", "HC1", "HC2", "HC3"},
        estimator="nbreg()",
    )
    if dispersion not in _FAMILIES:
        raise SpecificationError(
            f"dispersion must be 'nb2' (Var = mu + alpha*mu^2) or 'nb1' "
            f"(Var = mu*(1 + alpha)), got {dispersion!r}."
        )
    family = _FAMILIES[dispersion]

    fe_parts: list[str] = list(fixed_effects) if fixed_effects else []
    has_fe = len(fe_parts) > 0
    if family == "nb1" and has_fe:
        raise NotImplementedError(
            "nbreg(): fixed_effects= is available for NB2 only. For NB1, put the "
            "effects in the formula as C(...)."
        )

    rhs_formula = formula.split("~", 1)[1].strip()
    used = [*fe_parts, *([cluster] if isinstance(cluster, str) else cluster or []),
            *(c for c in (offset, weights) if c is not None)]
    work, lhs, x_terms = design_frame(formula, data, used)
    sample_index = work.index
    work = work.reset_index(drop=True)

    # Omit regressors collinear with earlier ones (or, with fixed effects,
    # absorbed by them), as Stata nbreg and R fixest::fenegbin do.
    Xdf = work[list(x_terms)].astype(float)
    if fe_parts:
        _omit = find_collinear(within(Xdf, [work[c].values for c in fe_parts]), ref=Xdf)
    else:
        _omit = [o for o in find_collinear(Xdf.assign(Intercept=1.0)[["Intercept", *Xdf.columns]]) if o != "Intercept"]
    report_omitted(_omit, collinear=collinear, estimator="nbreg()")
    omitted = tuple(_omit)
    x_terms = [c for c in x_terms if c not in omitted]

    y = work[lhs].astype(float).values
    X = work[x_terms].astype(float).values
    if X.shape[1] == 0:
        raise SpecificationError("nbreg() requires at least one regressor in the RHS.")
    # Pooled NB includes an intercept; with FE absorbed the intercept is
    # collinear with the FE and is omitted (matches R fixest::fenegbin).
    if has_fe:
        design_names = list(x_terms)
    else:
        X = np.column_stack([np.ones(len(work)), X])
        design_names = ["Intercept", *x_terms]
    if offset is not None:
        off = work[offset].astype(float).values
    else:
        off = np.zeros(len(work))
    if weights is not None:
        wts = work[weights].astype(float).values
    else:
        wts = np.ones(len(work))

    fe_groups = [work[c].astype("category").cat.codes.values for c in fe_parts]
    has_fe = len(fe_parts) > 0

    res = _fit_nb(
        y=y, X=X, fe_groups=fe_groups, has_fe=has_fe, family=family,
        wts=wts, off=off,
    )
    beta = res["beta"]
    fe_effects = res["fe_effects"]
    alpha = res["alpha"]
    eta = X @ beta + off
    if has_fe:
        eta = eta + _add_fe(fe_effects, fe_groups)
    mu = np.exp(eta)

    n = len(y)
    k = len(x_terms)
    n_absorbed = _count_absorbed_dof(work, fe_parts) if has_fe else 0

    names = [] if cluster is None else [cluster] if isinstance(cluster, str) else list(cluster)
    cov = _nb_vcov(
        y=y, X=X, alpha=alpha, mu=mu, family=family, fe_groups=fe_groups,
        clusters=[pd.factorize(work[c])[0] for c in names], cov_type=cov_type,
        stata=vcov_backend == "stata", wts=wts,
    )
    se = errors.se_from_vcov(cov, "nbreg()")
    zstat = beta / np.where(se > 0, se, np.nan)
    pval = 2.0 * (1.0 - _norm_cdf(np.abs(zstat)))
    crit = _norm_ppf(0.975)
    ci = np.column_stack([beta - crit * se, beta + crit * se])

    coefficients = pd.Series(beta, index=design_names)
    std_errors = pd.Series(se, index=design_names)
    z_stats = pd.Series(zstat, index=design_names)
    p_values = pd.Series(pval, index=design_names)
    conf_int = pd.DataFrame({"lower": ci[:, 0], "upper": ci[:, 1]}, index=design_names)

    df_resid = max(n - n_absorbed - k, 1)
    llf = float(res["loglik"])
    deviance = float(_nb_deviance(y, mu, alpha, family, wts))
    pseudo_r2 = float(1.0 - llf / res["ll_null"])

    fitted = pd.Series(mu, index=sample_index, name="fitted_mean")

    cov_label = (
        (f"cluster({cluster})" if isinstance(cluster, str)
         else "cluster(" + ", ".join(cluster) + ")")
        if cluster is not None else cov_type
    )

    return stamp_omitted(NegBinResult(
        formula=formula,
        rhs_formula=rhs_formula,
        nobs=n,
        df_resid=df_resid,
        df_model=X.shape[1],
        cov_type=cov_label,
        dispersion=family,
        coefficients=coefficients,
        std_errors=std_errors,
        z_stats=z_stats,
        p_values=p_values,
        conf_int=conf_int,
        llf=llf,
        deviance=deviance,
        pseudo_r2=pseudo_r2,
        alpha=float(alpha),
        n_absorbed=n_absorbed,
        fixed_effects=fe_parts,
        fitted=fitted,
        call=call,
        vcov_backend=vcov_backend,
        _cov=pd.DataFrame(cov, index=design_names, columns=design_names),
        _x_terms=design_names,
        _work=work,
        _y=y,
        _X=X,
        _fe_groups=fe_groups,
        _fe_effects=fe_effects,
        _off=off,
        _wts=wts,
        _has_fe=has_fe,
    ), omitted)


# --------------------------------------------------------------------------- #
# Variance / likelihood
# --------------------------------------------------------------------------- #
class _Parts(NamedTuple):
    """Derivatives of each log-likelihood contribution in ``eta = log(mu)`` and ``aux``.

    ``aux`` is the log of the dispersion parameter.  ``s_*`` are scores, ``h_*`` minus
    the second derivatives (the observed information).
    """

    s_eta: np.ndarray
    s_aux: np.ndarray
    h_eta: np.ndarray
    h_cross: np.ndarray
    h_aux: np.ndarray


def _parts(y: np.ndarray, mu: np.ndarray, aux: float, family: str) -> _Parts:
    from scipy.special import digamma, polygamma

    d = float(np.exp(aux))
    if family == "nb2":  # Var = mu + d mu^2
        a = 1.0 / d
        p = 1.0 / (1.0 + d * mu)
        t1 = a * (digamma(a) - digamma(y + a) + np.log1p(d * mu))
        t2 = a**2 * (polygamma(1, y + a) - polygamma(1, a))
        return _Parts(
            s_eta=(y - mu) * p, s_aux=t1 + (y - mu) * p,
            h_eta=mu * p**2 * (1.0 + d * y), h_cross=d * mu * p**2 * (y - mu),
            h_aux=t1 - t2 + mu * p * (d * p * (y - mu) - 1.0),
        )
    # nb1: Var = mu (1 + d), a gamma-Poisson of shape mu / d
    m = mu / d
    u = digamma(y + m) - digamma(m) - np.log1p(d)
    dd = -m * (u + m * (polygamma(1, y + m) - polygamma(1, m)))
    return _Parts(
        s_eta=m * u, s_aux=-m * u + y - (y + m) * d / (1.0 + d),
        h_eta=dd, h_cross=m * d / (1.0 + d) - dd,
        h_aux=d * (y - m * (1.0 + 2.0 * d)) / (1.0 + d) ** 2 + dd,
    )


def _nb_loglik(
    y: np.ndarray, mu: np.ndarray, alpha: float, family: str,
    wts: np.ndarray | None = None,
) -> float:
    from scipy.special import gammaln

    shape = 1.0 / alpha if family == "nb2" else mu / alpha
    ratio = alpha * mu if family == "nb2" else alpha  # odds of one more event
    with np.errstate(divide="ignore", invalid="ignore"):
        log_ratio = np.log(ratio) * np.ones_like(mu)
        term = (
            gammaln(y + shape) - gammaln(shape) - gammaln(y + 1.0)
            + np.where(y > 0, y * log_ratio, 0.0) - (y + shape) * np.log1p(ratio)
        )
    return float(np.sum(term if wts is None else wts * term))


def _nb_deviance(
    y: np.ndarray, mu: np.ndarray, alpha: float, family: str, wts: np.ndarray,
) -> float:
    """Twice the likelihood lost against ``mu = y`` (whose zeros contribute 0)."""
    some = y > 0
    saturated = _nb_loglik(y[some], y[some], alpha, family, wts[some])
    return 2.0 * (saturated - _nb_loglik(y, mu, alpha, family, wts))


# --------------------------------------------------------------------------- #
# Fitting
# --------------------------------------------------------------------------- #
def _fit_nb(
    *,
    y: np.ndarray, X: np.ndarray, fe_groups: list[np.ndarray],
    has_fe: bool, family: str, wts: np.ndarray, off: np.ndarray,
) -> dict[str, Any]:
    """Joint MLE of (beta, alpha)."""
    if not has_fe:
        return _fit_nb_pooled(y=y, X=X, family=family, wts=wts, off=off)
    return _fit_nb_fe(y=y, X=X, fe_groups=fe_groups, wts=wts, off=off)


def _fit_nb_pooled(*, y: np.ndarray, X: np.ndarray, family: str,
                   wts: np.ndarray, off: np.ndarray) -> dict[str, Any]:
    """Newton's method on (beta, log alpha) with exact derivatives.

    Starts from the Poisson fit.  A step that does not raise the likelihood is
    halved, and where the information is not positive definite its eigenvalues
    are made so, which keeps every step an ascent direction.
    """
    n, k = X.shape
    scale = np.sqrt(np.average(X**2, axis=0, weights=wts))
    Xs = X / scale
    beta = np.linalg.lstsq(Xs * np.sqrt(wts)[:, None],
                           (np.log(y + 0.5) - off) * np.sqrt(wts), rcond=None)[0]
    for _ in range(100):  # Poisson
        mu = np.exp(np.clip(Xs @ beta + off, -700, 700))
        step = np.linalg.lstsq(
            Xs * np.sqrt(wts * mu)[:, None], (y - mu) / mu * np.sqrt(wts * mu), rcond=None)[0]
        beta = beta + step
        if np.max(np.abs(step)) < 1e-10:
            break
    mu = np.exp(Xs @ beta + off)
    aux = _profile_aux(y, mu, family, wts)
    theta = np.append(beta, aux)

    def loglik(t: np.ndarray) -> float:
        value = _nb_loglik(y, np.exp(np.clip(Xs @ t[:k] + off, -700, 700)),
                           float(np.exp(t[k])), family, wts)
        return value if np.isfinite(value) else -np.inf

    ll = loglik(theta)
    for _ in range(200):
        mu = np.exp(Xs @ theta[:k] + off)
        q = _parts(y, mu, float(theta[k]), family)
        g = np.append(Xs.T @ (wts * q.s_eta), wts @ q.s_aux)
        H = np.empty((k + 1, k + 1))
        H[:k, :k] = Xs.T @ ((wts * q.h_eta)[:, None] * Xs)
        H[:k, k] = H[k, :k] = Xs.T @ (wts * q.h_cross)
        H[k, k] = wts @ q.h_aux
        at_floor = theta[k] <= _AUX_RANGE[0] and g[k] < 0
        if at_floor:  # no overdispersion: beta alone, at the Poisson limit
            H[:k, k] = H[k, :k] = g[k] = 0.0
            H[k, k] = 1.0
        values, vectors = np.linalg.eigh(H)
        values = np.maximum(np.abs(values), 1e-10 * np.max(np.abs(values)))
        step = vectors @ ((vectors.T @ g) / values)
        size = 1.0
        while size > 1e-10:
            trial = theta + size * step
            trial[k] = np.clip(trial[k], *_AUX_RANGE)
            ll_trial = loglik(trial)
            if ll_trial >= ll - 1e-12 * abs(ll):
                break
            size /= 2.0
        else:
            break
        theta, ll = trial, ll_trial
        if np.max(np.abs(step)) < 1e-11 * (1.0 + np.max(np.abs(theta))):
            break
    alpha = float(np.exp(theta[k]))
    ll_null = _nb_loglik(y, np.full(n, max(np.mean(y), 1e-8)), alpha, family, wts)
    return {"beta": theta[:k] / scale, "fe_effects": [], "alpha": alpha,
            "loglik": ll, "ll_null": ll_null}


def _fit_nb_fe(*, y: np.ndarray, X: np.ndarray, fe_groups: list[np.ndarray],
               wts: np.ndarray, off: np.ndarray,
               max_outer: int = 100, tol: float = 1e-10) -> dict[str, Any]:
    """NB2: IRLS with N-way FE absorption (alternating projections) + profiled alpha."""
    n, k = X.shape
    beta = np.zeros(k)
    fe_effects = [np.zeros(int(np.unique(g).size)) for g in fe_groups]
    alpha = 1.0

    mu0 = np.full(n, max(np.mean(y), 1e-8))
    ll_null = _nb_loglik(y, mu0, alpha, "nb2", wts)

    for _ in range(max_outer):
        eta = X @ beta + off + _add_fe(fe_effects, fe_groups)
        mu = np.clip(np.exp(eta), 1e-12, None)
        alpha = float(np.exp(_profile_aux(y, mu, "nb2", wts)))
        W = mu / (1.0 + alpha * mu) * wts
        z = eta + (y - mu) / mu
        beta, fe_effects = _wls_fe(z, X, W, fe_groups, beta, fe_effects)
        eta_new = X @ beta + off + _add_fe(fe_effects, fe_groups)
        if np.max(np.abs(eta_new - eta)) < tol:
            break

    mu = np.clip(np.exp(X @ beta + off + _add_fe(fe_effects, fe_groups)), 1e-12, None)
    alpha = float(np.exp(_profile_aux(y, mu, "nb2", wts)))
    ll = _nb_loglik(y, mu, alpha, "nb2", wts)
    return {"beta": beta, "fe_effects": fe_effects, "alpha": alpha,
            "loglik": ll, "ll_null": ll_null}


_AUX_RANGE = (float(np.log(1e-7)), float(np.log(1e7)))


def _profile_aux(y: np.ndarray, mu: np.ndarray, family: str, wts: np.ndarray) -> float:
    """The log dispersion that maximizes the likelihood given the means."""
    def score(aux: float) -> float:
        return float(wts @ _parts(y, mu, aux, family).s_aux)

    grid = np.linspace(-12.0, 12.0, 25)
    values = np.array([score(a) for a in grid])
    falls = np.flatnonzero((values[:-1] > 0) & (values[1:] <= 0))
    if len(falls) == 0:  # no overdispersion: the Poisson limit
        return _AUX_RANGE[0] if values[len(values) // 2] <= 0 else _AUX_RANGE[1]
    return float(brentq(score, grid[falls[-1]], grid[falls[-1] + 1], xtol=1e-13, rtol=1e-13))


def _wls_fe(z: np.ndarray, X: np.ndarray, W: np.ndarray,
            fe_groups: list[np.ndarray], beta0: np.ndarray,
            fe0: list[np.ndarray]) -> tuple[np.ndarray, list[np.ndarray]]:
    """One weighted-least-squares step with N-way FE absorbed by iterative
    within-demeaning (Gauss-Seidel alternating projections).  The objective is
    ``sum_i W_i (z_i - x_i'beta - fe_i)^2``; the FE effects are the ``W``-weighted
    group means of the residual after the regressors are projected out."""
    beta = beta0.copy()
    fe_effects = [f.copy() for f in fe0]
    sqrtW = np.sqrt(W)
    Xs = X * sqrtW[:, None]
    zs = z * sqrtW
    for _ in range(500):
        # residual after removing current FE contributions
        resid = zs.copy()
        for gi, g in enumerate(fe_groups):
            resid = resid - fe_effects[gi][g] * sqrtW
        # update beta given FE
        try:
            beta = np.linalg.lstsq(Xs, resid, rcond=None)[0]
        except np.linalg.LinAlgError:
            beta = beta0
        # residual after removing regressors (for FE update)
        resid = zs - Xs @ beta
        prev = [f.copy() for f in fe_effects]
        for gi, g in enumerate(fe_groups):
            # subtract the OTHER FE dimensions, keep only dimension gi's resid
            full = resid.copy()
            for gj, gx in enumerate(fe_groups):
                if gj != gi:
                    full = full - fe_effects[gj][gx] * sqrtW
            num = np.bincount(g, weights=(full / np.where(sqrtW > 0, sqrtW, 1.0)) * W,
                              minlength=prev[gi].size)
            den = np.bincount(g, weights=W, minlength=prev[gi].size)
            fe_effects[gi] = np.where(den > 0, num / den, 0.0)
        delta = max(np.max(np.abs(fe_effects[i] - prev[i]))
                    for i in range(len(fe_effects)))
        if delta < 1e-10:
            break
    return beta, fe_effects


def _count_absorbed_dof(df: pd.DataFrame, fe_cols: list[str]) -> int:
    if not fe_cols:
        return 0
    n_groups = sum(df[c].nunique() for c in fe_cols)
    return n_groups - (len(fe_cols) - 1)


def _add_fe(fe_effects: list[np.ndarray], fe_groups: list[np.ndarray]) -> np.ndarray:
    """Sum the per-group FE contributions into a length-n vector."""
    out = np.zeros(len(fe_groups[0]) if fe_groups else 0)
    for fef, g in zip(fe_effects, fe_groups):
        out = out + fef[g]
    return out


# --------------------------------------------------------------------------- #
# Covariance
# --------------------------------------------------------------------------- #
def _nb_vcov(
    *,
    y: np.ndarray, X: np.ndarray, alpha: float, mu: np.ndarray, family: str,
    fe_groups: list[np.ndarray], clusters: list[np.ndarray], cov_type: str,
    stata: bool, wts: np.ndarray,
) -> np.ndarray:
    """Covariance of ``beta``.

    Stata and ``fixest`` invert the observed information of ``(beta, log alpha)``, and
    their robust and clustered errors use the scores of all parameters.  R's
    ``glm.nb`` treats alpha as known and uses the expected information; that is the
    pooled NB2 fit under ``convention="r"``.  Fixed effects are parameters too.  Removing them from the
    regressors by weighted least squares gives the ``beta`` block that their dummies
    would give.
    """
    n, k = X.shape
    q = _parts(y, mu, float(np.log(alpha)), family)
    expected = not stata and not fe_groups and family == "nb2"
    w = wts * (mu / (1.0 + alpha * mu) if expected else q.h_eta)
    # alpha enters as one more regressor, h_cross / h_eta, in the weighted problem.
    extra = np.zeros(n) if expected else q.h_cross / q.h_eta
    D = np.column_stack([X, extra])
    R = _weighted_within(D, w, fe_groups) if fe_groups else D
    H = R.T @ (w[:, None] * R)
    scores = (wts * q.s_eta)[:, None] * R
    if not expected:
        H[k, k] = wts @ q.h_aux - np.sum(w * extra**2) + H[k, k]
        scores[:, k] = wts * q.s_aux - (wts * q.s_eta) * (extra - R[:, k])
        if np.log(alpha) <= _AUX_RANGE[0]:
            H, scores = H[:k, :k], scores[:, :k]
    else:
        H, scores = H[:k, :k], scores[:, :k]
    bread = np.linalg.pinv(H, hermitian=True)

    if clusters:
        meat = np.zeros_like(H)
        for size in range(1, len(clusters) + 1):
            for subset in combinations(clusters, size):
                codes = pd.DataFrame(dict(enumerate(subset))).groupby(
                    list(range(size)), sort=False).ngroup().to_numpy()
                sums = group_sums(scores, codes)
                meat += (-1.0) ** (size + 1) * sums.T @ sums
        G = min(len(np.unique(c)) for c in clusters)
        # fixest counts effects nested in a cluster variable as none.
        factor = G / (G - 1) * (1.0 if stata else (n - 1) / (n - k - _free_effects(
            fe_groups, clusters)))
        return np.asarray(factor * (bread @ meat @ bread)[:k, :k])
    K = k + _free_effects(fe_groups, [])
    if cov_type == "nonrobust":
        factor = 1.0 if stata or not fe_groups else (n - 1) / (n - K)
        return np.asarray(factor * bread[:k, :k])
    weight = np.ones(n)
    if cov_type == "HC1":
        weight = np.full(n, n / (n - 1) if stata else (n - 1) / (n - K) if fe_groups else n / (n - K))
    elif cov_type in ("HC2", "HC3"):
        h = np.einsum("ij,jl,il->i", R[:, :k], bread[:k, :k], R[:, :k]) * w
        weight = 1.0 / (1.0 - h) ** (1 if cov_type == "HC2" else 2)
    meat = scores.T @ (weight[:, None] * scores)
    return np.asarray((bread @ meat @ bread)[:k, :k])


def _weighted_within(A: np.ndarray, w: np.ndarray, groups: list[np.ndarray]) -> np.ndarray:
    """Residuals of weighted least squares on the dummies of every group."""
    A = A.copy()
    for _ in range(10_000):
        before = A.copy()
        for g in groups:
            total = np.bincount(g, weights=w)
            for j in range(A.shape[1]):
                A[:, j] -= (np.bincount(g, weights=w * A[:, j]) / total)[g]
        if len(groups) == 1 or np.max(np.abs(A - before)) <= 1e-12 * max(1.0, np.max(np.abs(A))):
            break
    return A


def _free_effects(groups: list[np.ndarray], clusters: list[np.ndarray]) -> int:
    """Fixed-effect parameters counted by fixest: those not nested in a cluster."""
    nested = [
        any(pd.Series(c).groupby(g).nunique().max() == 1 for c in clusters) for g in groups]
    sizes = [len(np.unique(g)) for g, inside in zip(groups, nested) if not inside]
    if not groups:
        return 0
    return max(sum(sizes) - max(len(sizes) - 1, 0), 1)


def _norm_cdf(x: np.ndarray) -> np.ndarray:
    from scipy import stats as _st
    return _st.norm.cdf(x)


def _norm_ppf(q: float) -> float:
    from scipy import stats as _st
    return float(_st.norm.ppf(q))
