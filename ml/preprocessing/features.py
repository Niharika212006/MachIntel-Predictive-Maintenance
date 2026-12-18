"""Schema validation and physical feature engineering for MachIntel."""

from __future__ import annotations

import math
from typing import Iterable

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

RAW_FEATURE_COLUMNS = [
    "Type",
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
]

RAW_NUMERIC_COLUMNS = [
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
]

ENGINEERED_NUMERIC_COLUMNS = [
    "temp_diff_k",
    "power_w",
    "wear_torque",
]

VALID_PRODUCT_TYPES = ("L", "M", "H")
LEAKAGE_AND_ID_COLUMNS = {
    "UDI",
    "Product ID",
    "Machine failure",
    "TWF",
    "HDF",
    "PWF",
    "OSF",
    "RNF",
}
TARGET_COLUMN = "Machine failure"


def validate_input_dataframe(df: pd.DataFrame, require_target: bool = False) -> None:
    """Validate incoming DataFrame schema and basic domain constraints."""
    missing_cols = [c for c in RAW_FEATURE_COLUMNS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"Missing required feature columns: {missing_cols}")

    if require_target and TARGET_COLUMN not in df.columns:
        raise ValueError(f"Missing target column: {TARGET_COLUMN}")

    invalid_types = set(df["Type"].dropna().astype(str).unique()) - set(VALID_PRODUCT_TYPES)
    if invalid_types:
        raise ValueError(f"Unsupported Product Type values: {sorted(invalid_types)}")


def select_safe_features(df: pd.DataFrame) -> pd.DataFrame:
    """Return a clean copy containing only allowed predictive input features."""
    validate_input_dataframe(df, require_target=False)
    safe_df = df[RAW_FEATURE_COLUMNS].copy()
    safe_df["Type"] = safe_df["Type"].astype(str)
    for col in RAW_NUMERIC_COLUMNS:
        safe_df[col] = pd.to_numeric(safe_df[col], errors="coerce")
    return safe_df


class PhysicalFeatureEngineer(BaseEstimator, TransformerMixin):
    """Add domain-informed physical interaction features without target leakage."""

    def __init__(self, include_engineered: bool = True) -> None:
        self.include_engineered = include_engineered

    def fit(self, X: pd.DataFrame, y: Iterable | None = None) -> "PhysicalFeatureEngineer":
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        df = select_safe_features(X)
        if not self.include_engineered:
            return df

        df["temp_diff_k"] = df["Process temperature [K]"] - df["Air temperature [K]"]
        df["power_w"] = (
            df["Torque [Nm]"]
            * df["Rotational speed [rpm]"]
            * (2.0 * math.pi / 60.0)
        )
        df["wear_torque"] = df["Tool wear [min]"] * df["Torque [Nm]"]
        return df

    def get_feature_names_out(self, input_features=None) -> np.ndarray:
        cols = list(RAW_FEATURE_COLUMNS)
        if self.include_engineered:
            cols.extend(ENGINEERED_NUMERIC_COLUMNS)
        return np.array(cols, dtype=object)


def build_preprocessor(include_engineered: bool = True) -> Pipeline:
    """Create a scikit-learn preprocessing pipeline for tabular sensor inputs."""
    numeric_cols = list(RAW_NUMERIC_COLUMNS)
    if include_engineered:
        numeric_cols.extend(ENGINEERED_NUMERIC_COLUMNS)

    numeric_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            (
                "onehot",
                OneHotEncoder(
                    categories=[list(VALID_PRODUCT_TYPES)],
                    handle_unknown="error",
                    sparse_output=False,
                ),
            ),
        ]
    )

    col_transformer = ColumnTransformer(
        transformers=[
            ("num", numeric_transformer, numeric_cols),
            ("cat", categorical_transformer, ["Type"]),
        ],
        remainder="drop",
        verbose_feature_names_out=False,
    )

    return Pipeline(
        steps=[
            ("engineer", PhysicalFeatureEngineer(include_engineered=include_engineered)),
            ("columns", col_transformer),
        ]
    )
