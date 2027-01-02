import warnings
from typing import Any

import numpy as np
import pandas as pd
from formulaic import Formula
from verimetrics.errors import DataError, RowsDroppedWarning, SpecificationError

from verimetrics._internal.errors import (
    columns_with_missing,
    empty_data_error,
    missing_column_error,
    rows_dropped_warning,
)


def parse_formula(
    formula: str,
    data: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    _validate_columns_in_data(formula, data)

    original_n = len(data)
    result = Formula(formula).get_model_matrix(data, na_action="drop")
    yy: pd.DataFrame = result.lhs
    XX: pd.DataFrame = result.rhs

    dropped = original_n - len(yy)
    if dropped > 0:
        cols = _find_missing_cols(formula, data)
        warnings.warn(rows_dropped_warning(dropped, original_n, cols), RowsDroppedWarning)

    if len(yy) == 0:
        cols = _find_missing_cols(formula, data)
        raise empty_data_error(original_n, dropped, cols)

    return yy, XX


def design_frame(
    formula: str, data: pd.DataFrame, columns: list[str],
) -> tuple[pd.DataFrame, str, list[str]]:
    """The evaluated formula next to other columns of the data, rows complete.

    Returns the frame, the name of its outcome column and those of its regressors,
    without the intercept.  ``columns`` (fixed effects, clusters, weights) keep
    their names; a regressor of the same name holds the same numbers.
    """
    _validate_columns_in_data(formula, data)
    for c in columns:
        if c not in data.columns:
            raise missing_column_error(c, data.columns.tolist())
    columns = list(dict.fromkeys(columns))
    design = Formula(formula).get_model_matrix(data, na_action="drop")
    if design.lhs.shape[1] != 1:
        raise SpecificationError(f"{formula!r} must have one outcome.")
    outcome = str(design.lhs.columns[0])
    X = design.rhs.drop(columns="Intercept", errors="ignore")
    frame = pd.concat([design.lhs, X.drop(columns=outcome, errors="ignore")], axis=1)
    others = [c for c in columns if c not in frame.columns]
    frame = frame.join(data[others])  # labels are unique: prepare_data() ran first
    frame = frame.dropna()

    dropped = len(data) - len(frame)
    used = list(dict.fromkeys([*(str(v) for v in Formula(formula).required_variables), *columns]))
    if dropped > 0:
        missing = columns_with_missing(data, [c for c in used if c in data.columns])
        if frame.empty:
            raise empty_data_error(len(data), dropped, missing)
        warnings.warn(
            rows_dropped_warning(dropped, len(data), missing), RowsDroppedWarning, stacklevel=4)
    return frame, outcome, [str(c) for c in X.columns]


def _validate_columns_in_data(formula: str, data: pd.DataFrame) -> None:
    f = Formula(formula)
    vars_needed: set[str] = {str(v) for v in f.required_variables}
    missing = sorted(v for v in vars_needed if v not in data.columns)
    if missing:
        raise missing_column_error(missing[0], data.columns.tolist())


def _find_missing_cols(formula: str, data: pd.DataFrame) -> list[str]:
    f = Formula(formula)
    vars_needed: set[str] = {str(v) for v in f.required_variables}
    return sorted(v for v in vars_needed if data[v].isna().any())

def _widen_numbers(data: pd.DataFrame) -> pd.DataFrame:
    """Store small number types as 64-bit ones.

    ``pd.read_stata`` keeps Stata's storage types, so an age arrives as
    ``int8``.  numpy then squares it in ``int8``: ``I(age**2)`` wraps around at
    127 and the regression is silently wrong.  Stata and R compute in double.
    """
    wider: dict[Any, str] = {}
    for name, dtype in data.dtypes.items():
        if isinstance(dtype, np.dtype):
            if dtype.kind in "iu" and dtype.itemsize < 8:
                wider[name] = "int64"
            elif dtype.kind == "f" and dtype.itemsize < 8:
                wider[name] = "float64"
        elif str(dtype) in ("Int8", "Int16", "Int32", "UInt8", "UInt16", "UInt32"):
            wider[name] = "Int64"
        elif str(dtype) == "Float32":
            wider[name] = "Float64"
    return data.astype(wider) if wider and data.columns.is_unique else data


def prepare_data(data: pd.DataFrame, cluster: object = None) -> pd.DataFrame:
    """Checks every estimator applies to *data* before reading the formula.

    0. **Small number types are widened** to 64 bits, so that formula terms such
       as ``I(age**2)`` cannot overflow.
    1. **Row labels must identify rows.**  ``pd.concat([before, after])``
       repeats the labels of its parts, and the estimators align the estimation
       sample with the data by label.  Data with repeated labels is renumbered
       0..N-1; residuals and fitted values then carry the row number.
    2. **Rows with a missing cluster or fixed-effect identifier are dropped**,
       with a warning, as Stata does (``markout`` on those variables).  Callers
       pass both in *cluster*; see :func:`group_columns`.
       Their number is kept in ``attrs`` so ``n_dropped`` counts them.

    The caller's frame is never modified.
    """
    if not isinstance(data, pd.DataFrame):
        return data
    data = _widen_numbers(data)
    if not data.index.is_unique:
        data = data.reset_index(drop=True)
    if cluster is None:
        return data
    names = [cluster] if isinstance(cluster, str) else cluster
    if not isinstance(names, (list, tuple)):
        return data
    cols = [c for c in names if isinstance(c, str) and c in data.columns]
    missing = data[cols].isna().any(axis=1).to_numpy()
    k = int(missing.sum())
    if k == 0 or k == len(data):
        return data
    warnings.warn(
        rows_dropped_warning(k, len(data), [c for c in cols if data[c].isna().any()]),
        RowsDroppedWarning,
        stacklevel=3,
    )
    data = data.loc[~missing]
    data.attrs = {**data.attrs, ROWS_DROPPED: k + int(data.attrs.get(ROWS_DROPPED, 0))}
    return data


def group_columns(*groups: object) -> list[str]:
    """Flatten column names given one by one or in lists, skipping ``None``."""
    out: list[str] = []
    for g in groups:
        out.extend([g] if isinstance(g, str) else [c for c in g if isinstance(c, str)]
                   if isinstance(g, (list, tuple)) else [])
    return list(dict.fromkeys(out))


#: ``DataFrame.attrs`` key for rows removed before the formula is evaluated.
ROWS_DROPPED = "_verimetrics_rows_dropped"


#: Column that carries the weights from the public function to the fit.
WEIGHTS = "_verimetrics_weights"


def attach_weights(
    data: pd.DataFrame, weights: str | np.ndarray | pd.Series,
) -> pd.DataFrame:
    """Validate analytic *weights* and store them as a column of *data*.

    Rows with a zero or missing weight are dropped with a warning, as in Stata.
    """
    if isinstance(weights, str):
        if weights not in data.columns:
            raise missing_column_error(weights, data.columns.tolist())
        values = pd.to_numeric(data[weights]).to_numpy(dtype=float, na_value=np.nan)
        name = weights
    else:
        values = np.asarray(weights, dtype=float).ravel()
        name = "weights"
        if len(values) != len(data):
            raise SpecificationError(
                f"weights array length ({len(values)}) does not match data rows ({len(data)})"
            )
    if np.any(values < 0) or np.any(np.isinf(values)):
        raise SpecificationError("Weights must be finite and non-negative.")
    keep = values > 0  # False for missing too
    if not keep.any():
        raise DataError("Every weight is zero or missing.")
    out = data.assign(**{WEIGHTS: values})
    if not keep.all():
        warnings.warn(
            f"Dropped {int((~keep).sum())} of {len(data)} rows with a zero or "
            f"missing weight in '{name}'.",
            RowsDroppedWarning,
            stacklevel=3,
        )
        out = out.loc[keep]
        out.attrs = {**data.attrs, ROWS_DROPPED: int((~keep).sum())}
    return out
