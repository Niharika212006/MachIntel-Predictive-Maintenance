"""Reproducible ML training, ablation, calibration, and held-out evaluation pipeline."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier
from sklearn.utils.class_weight import compute_sample_weight

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.preprocessing.features import (  # noqa: E402
    RAW_FEATURE_COLUMNS,
    RAW_NUMERIC_COLUMNS,
    TARGET_COLUMN,
    build_preprocessor,
    select_safe_features,
    validate_input_dataframe,
)

RANDOM_SEED = 42
MODEL_VERSION = "machintel-v1.0.0"


def expected_calibration_error(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    for i in range(n_bins):
        mask = (y_prob >= bins[i]) & (y_prob < bins[i + 1] if i < n_bins - 1 else y_prob <= bins[i + 1])
        if np.any(mask):
            bin_acc = float(np.mean(y_true[mask]))
            bin_conf = float(np.mean(y_prob[mask]))
            ece += (np.sum(mask) / n) * abs(bin_acc - bin_conf)
    return float(ece)


def compute_metrics(y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5) -> dict:
    y_pred = (y_prob >= threshold).astype(int)
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    fnr = fn / (fn + tp) if (fn + tp) > 0 else 0.0
    roc_auc = float(roc_auc_score(y_true, y_prob)) if len(np.unique(y_true)) > 1 else 0.0
    pr_auc = float(average_precision_score(y_true, y_prob)) if len(np.unique(y_true)) > 1 else 0.0
    return {
        "threshold": round(float(threshold), 4),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(roc_auc, 4),
        "pr_auc": round(pr_auc, 4),
        "brier_score": round(float(brier_score_loss(y_true, y_prob)), 5),
        "ece_10bin": round(expected_calibration_error(y_true, y_prob, n_bins=10), 5),
        "false_positive_rate": round(float(fpr), 4),
        "false_negative_rate": round(float(fnr), 4),
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
    }


def select_operational_threshold(y_val: np.ndarray, y_val_prob: np.ndarray) -> tuple[float, dict]:
    """Select threshold on validation set optimising F1 while preferring recall >= 0.80."""
    candidates = np.round(np.arange(0.10, 0.91, 0.01), 2)
    records = []
    for thr in candidates:
        m = compute_metrics(y_val, y_val_prob, threshold=float(thr))
        records.append(m)

    high_recall = [r for r in records if r["recall"] >= 0.80]
    pool = high_recall if high_recall else records
    best = max(pool, key=lambda r: (r["f1_score"], r["recall"], -r["false_positive_rate"]))
    return float(best["threshold"]), best


def build_reference_stats(X_train: pd.DataFrame) -> dict:
    """Compute reference feature distributions on training split for drift monitoring."""
    stats: dict[str, dict] = {"numeric": {}, "categorical": {}}
    for col in RAW_NUMERIC_COLUMNS:
        series = pd.to_numeric(X_train[col], errors="coerce").dropna()
        counts, bin_edges = np.histogram(series.to_numpy(), bins=10)
        probs = (counts / max(len(series), 1)).tolist()
        stats["numeric"][col] = {
            "mean": round(float(series.mean()), 4),
            "std": round(float(series.std()), 4),
            "min": round(float(series.min()), 4),
            "p05": round(float(series.quantile(0.05)), 4),
            "p25": round(float(series.quantile(0.25)), 4),
            "median": round(float(series.median()), 4),
            "p75": round(float(series.quantile(0.75)), 4),
            "p95": round(float(series.quantile(0.95)), 4),
            "max": round(float(series.max()), 4),
            "hist_edges": [round(float(x), 4) for x in bin_edges],
            "hist_probs": [round(float(p), 5) for p in probs],
        }
    type_counts = X_train["Type"].value_counts(normalize=True).to_dict()
    stats["categorical"]["Type"] = {str(k): round(float(v), 4) for k, v in type_counts.items()}
    return stats


def run_training(dataset_path: Path, artifacts_dir: Path, reports_dir: Path) -> dict:
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    raw_df = pd.read_csv(dataset_path)
    validate_input_dataframe(raw_df, require_target=True)

    X_all = select_safe_features(raw_df)
    y_all = raw_df[TARGET_COLUMN].astype(int).to_numpy()

    # Stratified 60% train / 20% val / 20% test split
    X_train_val, X_test, y_train_val, y_test = train_test_split(
        X_all, y_all, test_size=0.20, stratify=y_all, random_state=RANDOM_SEED
    )
    X_train, X_val, y_train, y_val = train_test_split(
        X_train_val, y_train_val, test_size=0.25, stratify=y_train_val, random_state=RANDOM_SEED
    )

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_SEED)

    # 1. Feature Engineering Ablation (Raw vs Engineered) via 5-fold CV on train split
    ablation_results = {}
    for flag, label in [(False, "raw_only"), (True, "raw_plus_engineered")]:
        ablation_results[label] = {}
        for name, est in [
            ("LogisticRegression", LogisticRegression(class_weight="balanced", max_iter=1000, random_state=RANDOM_SEED)),
            ("RandomForest", RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=RANDOM_SEED, n_jobs=-1)),
            ("GradientBoosting", GradientBoostingClassifier(n_estimators=150, learning_rate=0.08, max_depth=3, random_state=RANDOM_SEED)),
        ]:
            pipe = Pipeline([("prep", build_preprocessor(include_engineered=flag)), ("clf", est)])
            fold_pr_aucs = []
            for tr_idx, va_idx in cv.split(X_train, y_train):
                X_tr, X_va = X_train.iloc[tr_idx], X_train.iloc[va_idx]
                y_tr, y_va = y_train[tr_idx], y_train[va_idx]
                pipe.fit(X_tr, y_tr)
                probs = pipe.predict_proba(X_va)[:, 1]
                fold_pr_aucs.append(average_precision_score(y_va, probs))
            ablation_results[label][name] = round(float(np.mean(fold_pr_aucs)), 4)

    # Retain engineered features if they improve or match CV PR-AUC across models
    eng_avg = float(np.mean(list(ablation_results["raw_plus_engineered"].values())))
    raw_avg = float(np.mean(list(ablation_results["raw_only"].values())))
    use_engineered = eng_avg >= raw_avg

    # 2. Candidate model tuning on X_train via 5-fold CV (scoring=average_precision / PR-AUC)
    candidates_spec = {
        "DummyBaseline": {
            "estimator": DummyClassifier(strategy="most_frequent"),
            "param_grid": {},
        },
        "LogisticRegression": {
            "estimator": LogisticRegression(class_weight="balanced", max_iter=1500, random_state=RANDOM_SEED),
            "param_grid": {"clf__C": [0.1, 1.0, 10.0]},
        },
        "DecisionTree": {
            "estimator": DecisionTreeClassifier(class_weight="balanced", random_state=RANDOM_SEED),
            "param_grid": {"clf__max_depth": [4, 6, 8, 12], "clf__min_samples_leaf": [3, 5, 10]},
        },
        "RandomForest": {
            "estimator": RandomForestClassifier(class_weight="balanced", n_estimators=250, random_state=RANDOM_SEED, n_jobs=-1),
            "param_grid": {"clf__max_depth": [8, 12, None], "clf__min_samples_leaf": [1, 3, 5]},
        },
        "GradientBoosting": {
            "estimator": GradientBoostingClassifier(random_state=RANDOM_SEED),
            "param_grid": {"clf__n_estimators": [120, 200], "clf__learning_rate": [0.05, 0.1], "clf__max_depth": [3, 4]},
        },
    }

    cv_model_summaries = {}
    fitted_val_models: dict[str, Pipeline] = {}
    val_metrics_table = {}

    for model_name, spec in candidates_spec.items():
        pipe = Pipeline([("prep", build_preprocessor(include_engineered=use_engineered)), ("clf", spec["estimator"])])
        if spec["param_grid"]:
            gs = GridSearchCV(
                estimator=pipe,
                param_grid=spec["param_grid"],
                scoring="average_precision",
                cv=cv,
                n_jobs=-1,
                refit=True,
            )
            gs.fit(X_train, y_train)
            best_pipe = gs.best_estimator_
            best_cv_score = float(gs.best_score_)
            best_params = gs.best_params_
        else:
            pipe.fit(X_train, y_train)
            best_pipe = pipe
            best_cv_score = float(average_precision_score(y_train, pipe.predict_proba(X_train)[:, 1]))
            best_params = {}

        val_probs = best_pipe.predict_proba(X_val)[:, 1]
        val_metrics = compute_metrics(y_val, val_probs, threshold=0.5)
        cv_model_summaries[model_name] = {
            "cv_mean_pr_auc": round(best_cv_score, 4),
            "best_params": best_params,
        }
        val_metrics_table[model_name] = val_metrics
        fitted_val_models[model_name] = best_pipe

    # Also test sample-weighted GradientBoosting vs unweighted
    gb_best_params = cv_model_summaries["GradientBoosting"]["best_params"]
    gb_weighted = Pipeline([
        ("prep", build_preprocessor(include_engineered=use_engineered)),
        ("clf", GradientBoostingClassifier(
            n_estimators=gb_best_params.get("clf__n_estimators", 200),
            learning_rate=gb_best_params.get("clf__learning_rate", 0.05),
            max_depth=gb_best_params.get("clf__max_depth", 4),
            random_state=RANDOM_SEED,
        )),
    ])
    sample_weights = compute_sample_weight(class_weight="balanced", y=y_train)
    gb_weighted.fit(X_train, y_train, clf__sample_weight=sample_weights)
    gb_w_val_probs = gb_weighted.predict_proba(X_val)[:, 1]
    val_metrics_table["GradientBoostingWeighted"] = compute_metrics(y_val, gb_w_val_probs, threshold=0.5)
    fitted_val_models["GradientBoostingWeighted"] = gb_weighted

    # Select winning candidate by validation PR-AUC (tie-break: F1 score)
    trainable_names = [k for k in val_metrics_table if k != "DummyBaseline"]
    best_model_name = max(
        trainable_names,
        key=lambda k: (val_metrics_table[k]["pr_auc"], val_metrics_table[k]["f1_score"]),
    )
    winning_pipeline = fitted_val_models[best_model_name]

    # 3. Calibration check on validation set (fitted strictly on X_train)
    raw_val_probs = winning_pipeline.predict_proba(X_val)[:, 1]
    raw_cal_metrics = {
        "brier": round(float(brier_score_loss(y_val, raw_val_probs)), 5),
        "ece": round(expected_calibration_error(y_val, raw_val_probs), 5),
        "pr_auc": round(float(average_precision_score(y_val, raw_val_probs)), 4),
    }

    cal_sigmoid = CalibratedClassifierCV(
        estimator=Pipeline([
            ("prep", build_preprocessor(include_engineered=use_engineered)),
            ("clf", winning_pipeline.named_steps["clf"].__class__(**winning_pipeline.named_steps["clf"].get_params())),
        ]),
        method="sigmoid",
        cv=5,
    )
    cal_sigmoid.fit(X_train, y_train)
    sig_val_probs = cal_sigmoid.predict_proba(X_val)[:, 1]
    sig_cal_metrics = {
        "brier": round(float(brier_score_loss(y_val, sig_val_probs)), 5),
        "ece": round(expected_calibration_error(y_val, sig_val_probs), 5),
        "pr_auc": round(float(average_precision_score(y_val, sig_val_probs)), 4),
    }

    cal_isotonic = CalibratedClassifierCV(
        estimator=Pipeline([
            ("prep", build_preprocessor(include_engineered=use_engineered)),
            ("clf", winning_pipeline.named_steps["clf"].__class__(**winning_pipeline.named_steps["clf"].get_params())),
        ]),
        method="isotonic",
        cv=5,
    )
    cal_isotonic.fit(X_train, y_train)
    iso_val_probs = cal_isotonic.predict_proba(X_val)[:, 1]
    iso_cal_metrics = {
        "brier": round(float(brier_score_loss(y_val, iso_val_probs)), 5),
        "ece": round(expected_calibration_error(y_val, iso_val_probs), 5),
        "pr_auc": round(float(average_precision_score(y_val, iso_val_probs)), 4),
    }

    # Choose best-calibrated pipeline if it improves Brier without sacrificing PR-AUC > 0.01
    cal_candidates = [
        ("uncalibrated", winning_pipeline, raw_val_probs, raw_cal_metrics),
        ("sigmoid", cal_sigmoid, sig_val_probs, sig_cal_metrics),
        ("isotonic", cal_isotonic, iso_val_probs, iso_cal_metrics),
    ]
    viable_cal = [
        c for c in cal_candidates if c[3]["pr_auc"] >= raw_cal_metrics["pr_auc"] - 0.01
    ]
    selected_cal_name, final_estimator, final_val_probs, final_cal_metrics = min(
        viable_cal, key=lambda c: c[3]["brier"]
    )

    # 4. Operational threshold selection strictly on validation set
    selected_threshold, selected_val_metrics = select_operational_threshold(y_val, final_val_probs)

    # 5. Final evaluation ONCE on untouched held-out test set
    test_probs = final_estimator.predict_proba(X_test)[:, 1]
    test_metrics = compute_metrics(y_test, test_probs, threshold=selected_threshold)
    dummy_test_probs = fitted_val_models["DummyBaseline"].predict_proba(X_test)[:, 1]
    dummy_test_metrics = compute_metrics(y_test, dummy_test_probs, threshold=0.5)

    # 6. Global permutation importance on validation set (raw input features)
    perm = permutation_importance(
        final_estimator,
        X_val,
        y_val,
        scoring="average_precision",
        n_repeats=15,
        random_state=RANDOM_SEED,
        n_jobs=-1,
    )
    global_importance = []
    for idx, feat in enumerate(RAW_FEATURE_COLUMNS):
        global_importance.append(
            {
                "feature": feat,
                "importance_mean": round(float(perm.importances_mean[idx]), 5),
                "importance_std": round(float(perm.importances_std[idx]), 5),
            }
        )
    global_importance.sort(key=lambda x: x["importance_mean"], reverse=True)

    # 7. Save reference distributions from training set
    reference_stats = build_reference_stats(X_train)

    # 8. Risk category boundaries aligned with the operational validation threshold
    # Low: below ~40% of alert threshold (near/below dataset base rate 3.4%)
    # Moderate: elevated below alert threshold; High: >= operational threshold; Critical: >= 0.50
    low_max = round(max(0.03, float(selected_threshold) * 0.4), 4)
    moderate_max = round(float(selected_threshold), 4)
    critical_min = round(min(0.80, max(0.50, float(selected_threshold) + 0.30)), 4)
    risk_boundaries = {
        "low_max": low_max,
        "moderate_max": moderate_max,
        "high_max": critical_min,
        "critical_min": critical_min,
    }

    metadata = {
        "model_version": MODEL_VERSION,
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "random_seed": RANDOM_SEED,
        "dataset": {
            "name": "UCI AI4I 2020 Predictive Maintenance Dataset",
            "doi": "10.24432/C5HS5C",
            "total_rows": int(len(raw_df)),
            "train_rows": int(len(X_train)),
            "val_rows": int(len(X_val)),
            "test_rows": int(len(X_test)),
            "train_failure_count": int(y_train.sum()),
            "val_failure_count": int(y_val.sum()),
            "test_failure_count": int(y_test.sum()),
        },
        "feature_engineering": {
            "include_engineered": bool(use_engineered),
            "ablation_cv_pr_auc": ablation_results,
            "input_features": RAW_FEATURE_COLUMNS,
            "excluded_leakage_and_id_columns": sorted(
                ["UDI", "Product ID", "Machine failure", "TWF", "HDF", "PWF", "OSF", "RNF"]
            ),
        },
        "cv_model_selection": cv_model_summaries,
        "validation_model_comparison_at_0_5": val_metrics_table,
        "selected_model_family": best_model_name,
        "calibration_comparison_on_val": {
            "uncalibrated": raw_cal_metrics,
            "sigmoid": sig_cal_metrics,
            "isotonic": iso_cal_metrics,
            "selected_calibration": selected_cal_name,
            "note": (
                "Outputs are reported as a calibrated model risk score (0-1); "
                "real-world failure probabilities require field calibration on live plant telemetry."
            ),
        },
        "selected_threshold": selected_threshold,
        "validation_metrics_at_selected_threshold": selected_val_metrics,
        "held_out_test_metrics": test_metrics,
        "held_out_dummy_baseline_metrics": dummy_test_metrics,
        "risk_boundaries": risk_boundaries,
        "global_permutation_importance": global_importance,
        "reference_stats": reference_stats,
    }

    artifact_bundle = {
        "model": final_estimator,
        "model_version": MODEL_VERSION,
        "threshold": selected_threshold,
        "risk_boundaries": risk_boundaries,
        "input_features": RAW_FEATURE_COLUMNS,
        "global_permutation_importance": global_importance,
        "reference_stats": reference_stats,
        "metadata": metadata,
    }

    artifact_path = artifacts_dir / "machintel_model_v1.joblib"
    metadata_path = artifacts_dir / "model_metadata_v1.json"
    joblib.dump(artifact_bundle, artifact_path)
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    # Evaluation charts
    plt.style.use("dark_background")

    # ROC & PR curves on held-out test set
    fpr_arr, tpr_arr, _ = roc_curve(y_test, test_probs)
    prec_arr, rec_arr, _ = precision_recall_curve(y_test, test_probs)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
    axes[0].plot(fpr_arr, tpr_arr, color="#38bdf8", lw=2, label=f"ROC-AUC = {test_metrics['roc_auc']:.4f}")
    axes[0].plot([0, 1], [0, 1], "--", color="#64748b")
    axes[0].set_title(f"Held-Out Test ROC Curve ({best_model_name})")
    axes[0].set_xlabel("False Positive Rate")
    axes[0].set_ylabel("True Positive Rate")
    axes[0].legend()

    axes[1].plot(rec_arr, prec_arr, color="#f59e0b", lw=2, label=f"PR-AUC = {test_metrics['pr_auc']:.4f}")
    axes[1].set_title(f"Held-Out Test Precision-Recall Curve")
    axes[1].set_xlabel("Recall")
    axes[1].set_ylabel("Precision")
    axes[1].legend()
    fig.tight_layout()
    fig.savefig(reports_dir / "roc_pr_curves.png", dpi=150)
    plt.close(fig)

    # Calibration curve on validation & test
    prob_true_val, prob_pred_val = calibration_curve(y_val, final_val_probs, n_bins=8, strategy="uniform")
    prob_true_test, prob_pred_test = calibration_curve(y_test, test_probs, n_bins=8, strategy="uniform")
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.plot(prob_pred_val, prob_true_val, "o-", color="#38bdf8", label=f"Validation ({selected_cal_name})")
    ax.plot(prob_pred_test, prob_true_test, "s-", color="#22c55e", label="Held-Out Test")
    ax.plot([0, 1], [0, 1], "--", color="#94a3b8", label="Perfect calibration")
    ax.set_title("Reliability / Calibration Curve")
    ax.set_xlabel("Mean Predicted Risk Score")
    ax.set_ylabel("Observed Failure Fraction")
    ax.legend()
    fig.tight_layout()
    fig.savefig(reports_dir / "calibration_curve.png", dpi=150)
    plt.close(fig)

    # Permutation importance plot
    fig, ax = plt.subplots(figsize=(8, 4.2))
    feats = [item["feature"] for item in reversed(global_importance)]
    vals = [item["importance_mean"] for item in reversed(global_importance)]
    errs = [item["importance_std"] for item in reversed(global_importance)]
    ax.barh(feats, vals, xerr=errs, color="#38bdf8", edgecolor="#0284c7")
    ax.set_title("Global Permutation Importance (Validation PR-AUC Drop)")
    ax.set_xlabel("Mean Decrease in PR-AUC")
    fig.tight_layout()
    fig.savefig(reports_dir / "feature_importance.png", dpi=150)
    plt.close(fig)

    return metadata


if __name__ == "__main__":
    meta = run_training(
        PROJECT_ROOT / "data" / "raw" / "ai4i2020.csv",
        PROJECT_ROOT / "ml" / "artifacts",
        PROJECT_ROOT / "reports",
    )
    print(json.dumps({
        "selected_model": meta["selected_model_family"],
        "calibration": meta["calibration_comparison_on_val"]["selected_calibration"],
        "threshold": meta["selected_threshold"],
        "held_out_test_metrics": meta["held_out_test_metrics"],
    }, indent=2))
