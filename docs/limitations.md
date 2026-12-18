# Known Limitations

1. **Synthetic Data:** The model is trained on UCI AI4I 2020 synthetic milling telemetry. Real-world machinery experiences sensor drift, unmodelled failure modes, and varying load profiles, so field deployment would require retraining on actual operational data.
2. **No Remaining Useful Life (RUL):** AI4I 2020 rows are independent observations rather than continuous run-to-failure unit histories, so the system estimates failure risk at the given sensor state rather than predicting exact failure dates or RUL.
3. **Health Indicator Definition:** The 0-100% health indicator is derived directly from `1 - model_risk_score` as a summary metric, not measured directly from vibration or oil-debris sensors.
4. **Statistical vs. Causal Explanations:** Permutation importance and local risk deltas show how sensitive the model is to each input feature, not proven physical causality.
5. **Scope:** This is an engineering student portfolio project built for study and demonstration; it is not certified for safety-critical control or affiliated with any industrial manufacturer.
