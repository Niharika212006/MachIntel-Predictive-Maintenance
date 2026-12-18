# Dataset Analysis (UCI AI4I 2020)

## Source & License

- **Dataset:** AI4I 2020 Predictive Maintenance Dataset (UCI ID `601`, DOI `10.24432/C5HS5C`)
- **Author:** Stephan Matzka (2020), HTW Berlin
- **License:** Creative Commons Attribution 4.0 International (CC BY 4.0)
- **Size:** 10,000 rows, 14 columns, 0 missing values, 0 exact duplicate rows

## Columns & Leakage Handling

| Column | Type | Used as Feature? | Notes |
| :--- | :--- | :---: | :--- |
| `UDI`, `Product ID` | `int64`, `str` | No | Row/sample identifiers |
| `Type` | `str` (`L`, `M`, `H`) | Yes | Product quality variant |
| `Air temperature [K]` | `float64` | Yes | Ambient air temp |
| `Process temperature [K]` | `float64` | Yes | Process temp |
| `Rotational speed [rpm]` | `int64` | Yes | Spindle speed |
| `Torque [Nm]` | `float64` | Yes | Shaft torque |
| `Tool wear [min]` | `int64` | Yes | Cumulative tool wear |
| `Machine failure` | `int64` (`0`/`1`) | Target | Primary binary label |
| `TWF`, `HDF`, `PWF`, `OSF`, `RNF` | `int64` | No | Failure sub-modes (excluded to prevent leakage) |

## Class Balance & Sub-Mode Notes

- **Normal (`0`):** 9,661 rows (96.61%)
- **Failure (`1`):** 339 rows (3.39%), imbalance ratio 28.5 : 1
- **By Product Type:** `L` = 6,000 (3.92% failure), `M` = 2,997 (2.77% failure), `H` = 1,003 (2.09% failure)
- **Sub-mode counts:** `HDF: 115`, `OSF: 98`, `PWF: 95`, `TWF: 46`, `RNF: 19`

One detail found during EDA: 9 rows have `Machine failure = 1` without any of the five sub-mode flags set, and 18 rows have `RNF = 1` while `Machine failure = 0` (consistent with random failure flags in the benchmark).

![Class and Failure Mode Distribution](../reports/eda_class_and_modes.png)

## Distributions & Outliers

| Feature | Mean | Std | Min | Median | Max | IQR Outliers |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `Air temperature [K]` | 300.00 | 2.00 | 295.3 | 300.1 | 304.5 | 0 |
| `Process temperature [K]` | 310.01 | 1.48 | 305.7 | 310.1 | 313.8 | 0 |
| `Rotational speed [rpm]` | 1538.78 | 179.28 | 1168 | 1503 | 2886 | 418 (4.18%) |
| `Torque [Nm]` | 39.99 | 9.97 | 3.8 | 40.1 | 76.6 | 69 (0.69%) |
| `Tool wear [min]` | 107.95 | 63.65 | 0 | 108 | 253 | 0 |

When checking IQR outliers against the failure target, **90.62%** of the extreme torque outliers were actual machine failures, and `8.37%` of rotational speed outliers were failures. Dropping statistical outliers would have removed the most informative failure cases, so all valid rows were kept.

## Sensor Correlations & Group Differences

Comparing normal vs. failed runs:
- `Torque [Nm]` averages `39.63 Nm` (normal) vs. `50.17 Nm` (failure), correlation `+0.1913`
- `Tool wear [min]` averages `106.69 min` (normal) vs. `143.78 min` (failure), correlation `+0.1054`
- `temp_diff_k` (`Process - Air`) averages `10.02 K` (normal) vs. `9.40 K` (failure), correlation `-0.1117`
- `power_w` (`Torque * omega`) averages `6244.55 W` (normal) vs. `7282.82 W` (failure), correlation `+0.1760`
- `wear_torque` (`Tool wear * Torque`) averages `4213.84` (normal) vs. `7187.94` (failure), correlation `+0.1904`

![Sensor Correlation Matrix](../reports/eda_correlation_heatmap.png)
