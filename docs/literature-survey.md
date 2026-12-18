# Literature Survey

## 1. Maintenance Paradigms

Industrial maintenance generally falls into three categories:
- **Reactive maintenance** waits until equipment breaks down before repairing it. It avoids upfront inspection cost on non-critical parts, but causes expensive unplanned downtime and secondary mechanical damage on critical machinery (Jardine, Lin, & Banjevic, 2006).
- **Preventive maintenance** replaces parts or inspects machines on fixed time or usage intervals. While much safer than run-to-failure, fixed schedules still replace healthy tooling early and can miss rapid wear occurring between intervals (Carvalho et al., 2019).
- **Condition-based and predictive maintenance (CBM/PdM)** tracks operating measurements such as temperature, speed, torque, and tool wear to spot degradation early and schedule targeted inspections before breakdown (Jardine et al., 2006; Cummins et al., 2024).

## 2. Tabular ML & Class Imbalance

Carvalho et al. (2019) reviewed machine learning methods in predictive maintenance and noted strong performance from Random Forests and Gradient Boosted Decision Trees on multi-sensor tabular data, largely because tree ensembles naturally model non-linear physical interactions without manual polynomial tuning.

Failure datasets are almost always heavily imbalanced (around 3.39% positive cases in AI4I 2020). As Cummins et al. (2024) point out, overall accuracy is misleading under imbalance; Precision-Recall AUC (PR-AUC), failure recall, precision, and false-negative rate give a much clearer picture of operational trade-offs. Cost-sensitive weighting or oversampling methods like SMOTE (Chawla et al., 2002) can boost minority recall, provided resampling stays strictly inside cross-validation training folds.

## 3. Explainability & Synthetic Benchmarks

Operators rarely act on an opaque probability score alone (Matzka, 2020; Cummins et al., 2024). Feature attribution methods such as SHAP (Lundberg & Lee, 2017) and permutation importance help explain which sensors drive a model's output, though statistical sensitivity does not prove physical root cause. Pairing model-level feature impact with transparent rule thresholds gives engineers practical context.

Finally, synthetic benchmarks like AI4I 2020 (Matzka, 2020) are valuable for reproducible research where real factory logs are confidential, but they lack multi-unit run-to-failure histories, sensor calibration drift, and unmodelled ambient effects. Any model trained on synthetic data must be retrained and re-calibrated on live plant data before deployment.

## References

1. Matzka, S. (2020). *AI4I 2020 Predictive Maintenance Dataset*. UCI Machine Learning Repository. DOI: https://doi.org/10.24432/C5HS5C
2. Matzka, S. (2020). Explainable Artificial Intelligence for Predictive Maintenance Applications. *2020 Third International Conference on Artificial Intelligence for Industries (AI4I)*, pp. 69-74. DOI: https://doi.org/10.1109/AI4I49448.2020.00023
3. Jardine, A. K. S., Lin, D., & Banjevic, D. (2006). A review on machinery diagnostics and prognostics implementing condition-based maintenance. *Mechanical Systems and Signal Processing*, 20(7), 1483-1510. DOI: https://doi.org/10.1016/j.ymssp.2005.09.012
4. Carvalho, T. P., Soares, F. A. A. de M. N., Vita, R., Francisco, R. da P., Basto, J. P., & Alcala, S. G. S. (2019). A systematic literature review of machine learning methods applied to predictive maintenance. *Computers & Industrial Engineering*, 137, 106024. DOI: https://doi.org/10.1016/j.cie.2019.106024
5. Cummins, L., Sommers, A., Ramezani, S. B., Mittal, S., Jabour, J. E., Seale, M., & Rahimi, S. (2024). Explainable Predictive Maintenance: A Survey of Current Methods, Challenges and Opportunities. *IEEE Access*, 12, 57574-57602. DOI: https://doi.org/10.1109/ACCESS.2024.3391130
6. Chawla, N. V., Bowyer, K. W., Hall, L. O., & Kegelmeyer, W. P. (2002). SMOTE: Synthetic Minority Over-sampling Technique. *Journal of Artificial Intelligence Research*, 16, 321-357. DOI: https://doi.org/10.1613/jair.953
7. Lundberg, S. M., & Lee, S.-I. (2017). A Unified Approach to Interpreting Model Predictions. *NeurIPS*, 30, 4768-4777. arXiv:1705.07874.
