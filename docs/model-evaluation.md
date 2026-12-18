# Model Evaluation & Selection

## Experimental Setup

- **Dataset:** UCI AI4I 2020 (10,000 rows, 339 failures)
- **Stratified Split (`random_state = 42`):** 6,000 train (203 failures), 2,000 validation (68 failures), 2,000 held-out test (68 failures)
- **Leakage Control:** Only `Type`, `Air temperature [K]`, `Process temperature [K]`, `Rotational speed [rpm]`, `Torque [Nm]`, and `Tool wear [min]` enter the pipeline.
- **Imputing & Scaling:** `SimpleImputer(median)` + `StandardScaler` for numeric features; `OneHotEncoder` for `Type` (`L`, `M`, `H`), fit strictly inside the training folds.

## Feature Engineering Ablation (5-Fold CV PR-AUC)

I tested whether adding three physical terms (`temp_diff_k`, `power_w`, and `wear_torque`) improved 5-fold cross-validation PR-AUC on the 6,000-row training split:

| Model | Raw Features | Raw + Physical Features | Gain |
| :--- | :---: | :---: | :---: |
| Logistic Regression (`balanced`) | 0.4510 | 0.4895 | +0.0385 |
| Random Forest (`balanced`) | 0.7347 | 0.8981 | +0.1634 |
| Gradient Boosting | 0.8013 | 0.9124 | +0.1111 |

Because all three models improved substantially, the engineered features were kept.

## Validation Comparison (Threshold = 0.50)

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | Brier |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Dummy (`most_frequent`) | 0.9660 | 0.0000 | 0.0000 | 0.0000 | 0.5000 | 0.0340 | 0.03400 |
| Logistic Regression (`C=0.1, balanced`) | 0.8460 | 0.1591 | 0.8235 | 0.2667 | 0.9031 | 0.4393 | 0.11580 |
| Decision Tree (`depth=6, leaf=10, balanced`) | 0.9470 | 0.3812 | 0.8971 | 0.5351 | 0.9222 | 0.7552 | 0.03542 |
| Random Forest (`depth=12, leaf=1, balanced`) | 0.9875 | 0.8644 | 0.7500 | 0.8031 | 0.9753 | 0.8464 | 0.01281 |
| **Gradient Boosting (`lr=0.05, depth=3, n=200`)** | **0.9895** | **0.9434** | **0.7353** | **0.8264** | **0.9873** | **0.8860** | **0.00851** |
| Gradient Boosting (`sample_weight=balanced`) | 0.9725 | 0.5670 | 0.8088 | 0.6667 | 0.9811 | 0.8614 | 0.02298 |

Unweighted Gradient Boosting gave the strongest PR-AUC (`0.8860`), ROC-AUC (`0.9873`), and Brier score (`0.00851`).

## Calibration & Threshold Tuning (Validation Set)

| Calibration | Val Brier | Val ECE (10-bin) | Val PR-AUC |
| :--- | :---: | :---: | :---: |
| Uncalibrated | 0.00851 | 0.00510 | 0.8860 |
| **Sigmoid (5-fold)** | **0.00817** | **0.00389** | **0.8851** |
| Isotonic (5-fold) | 0.00823 | 0.00455 | 0.8768 |

Sigmoid calibration lowered both Brier score and ECE without hurting PR-AUC. At `threshold = 0.50`, failure recall was `73.53%`, missing too many true failures. Searching thresholds on the validation set to maximize F1 with recall >= 80% gave **`threshold = 0.10`** (Validation F1 = `0.7746`, Recall = `80.88%`, Precision = `74.32%`).

Risk category cutoffs were set around that threshold (`Low < 0.04`, `Moderate [0.04, 0.10)`, `High [0.10, 0.50)`, `Critical >= 0.50`).

![Calibration Curve](../reports/calibration_curve.png)

## Final Held-Out Test Evaluation (`n = 2,000`, `68` Failures)

Evaluated once on the held-out test set at `threshold = 0.10`:

- **Accuracy:** `98.55%`
- **Precision:** `75.32%`
- **Recall:** `85.29%` (58 of 68 failures detected; FNR `14.71%`)
- **F1-Score:** `80.00%`
- **ROC-AUC:** `0.9611` | **PR-AUC:** `0.8994`
- **False-Positive Rate:** `0.98%` (19 false alarms out of 1,932 normal observations)
- **Confusion Matrix:** `TN=1913, FP=19, FN=10, TP=58`
- **Brier / 10-bin ECE:** `0.00649 / 0.00401`

![ROC and PR Curves](../reports/roc_pr_curves.png)

## Global Permutation Importance (Validation PR-AUC Drop)

1. `Torque [Nm]`: `0.76903` (+/- `0.01806`)
2. `Rotational speed [rpm]`: `0.58363` (+/- `0.02539`)
3. `Tool wear [min]`: `0.36356` (+/- `0.02362`)
4. `Air temperature [K]`: `0.28416` (+/- `0.02058`)
5. `Process temperature [K]`: `0.21287` (+/- `0.01419`)
6. `Type`: `0.05163` (+/- `0.01435`)

![Global Permutation Importance](../reports/feature_importance.png)
