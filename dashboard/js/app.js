"use strict";

const RISK_COLORS = {
  Low: "#22c55e",
  Moderate: "#f59e0b",
  High: "#f97316",
  Critical: "#ef4444",
};

const RISK_SYMBOLS = {
  Low: "●",
  Moderate: "▲",
  High: "◆",
  Critical: "■",
};

const state = {
  charts: {},
  summary: null,
  historyItems: [],
  simPollTimer: null,
  modelLoaded: false,
};

function escapeHtml(val) {
  const str = String(val ?? "");
  return str
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatRiskBadge(category) {
  const sym = RISK_SYMBOLS[category] || "•";
  return `<span class="risk-pill risk-${escapeHtml(category)}">${sym} ${escapeHtml(category)}</span>`;
}

function formatSourceBadge(item) {
  if (item.is_simulated) {
    return `<span class="source-tag source-sim">SIMULATED</span>`;
  }
  return `<span class="source-tag">${escapeHtml(item.source_type || "batch")}</span>`;
}

async function apiJson(url, options = {}) {
  const resp = await fetch(url, options);
  const text = await resp.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!resp.ok) {
    const detail = data?.detail || data?.message || `HTTP ${resp.status}`;
    throw new Error(detail);
  }
  return data;
}

function showError(msg) {
  const el = document.getElementById("error-banner");
  el.textContent = msg;
  el.hidden = false;
}

function clearError() {
  const el = document.getElementById("error-banner");
  el.hidden = true;
  el.textContent = "";
}

function setupTabs() {
  const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
  const panels = Array.from(document.querySelectorAll('[role="tabpanel"]'));

  function selectTab(targetTab) {
    tabs.forEach((tab) => {
      const selected = tab === targetTab;
      tab.setAttribute("aria-selected", selected ? "true" : "false");
    });
    panels.forEach((panel) => {
      const active = panel.getAttribute("aria-labelledby") === targetTab.id;
      panel.hidden = !active;
    });
    if (targetTab.id === "tab-history") loadHistoryTable();
    if (targetTab.id === "tab-simulation") loadDriftStatus();
    if (targetTab.id === "tab-model" && !state.modelLoaded) loadModelPerformance();
  }

  tabs.forEach((tab, idx) => {
    tab.addEventListener("click", () => selectTab(tab));
    tab.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight") {
        e.preventDefault();
        const next = tabs[(idx + 1) % tabs.length];
        next.focus();
        selectTab(next);
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        const prev = tabs[(idx - 1 + tabs.length) % tabs.length];
        prev.focus();
        selectTab(prev);
      }
    });
  });
}

function destroyChart(key) {
  if (state.charts[key]) {
    state.charts[key].destroy();
    delete state.charts[key];
  }
}

function updateSystemStatus(health, simStatus) {
  const pillApi = document.getElementById("pill-api");
  const pillModel = document.getElementById("pill-model");
  const pillSim = document.getElementById("pill-sim");

  document.getElementById("status-api").textContent = health.status === "ok" ? "Online" : "Degraded";
  pillApi.className = `status-pill ${health.status === "ok" ? "ok" : "warn"}`;

  document.getElementById("status-model").textContent = health.model_available
    ? `Ready (${health.model_version})`
    : "Unavailable";
  pillModel.className = `status-pill ${health.model_available ? "ok" : "err"}`;

  const simState = simStatus?.status || "stopped";
  document.getElementById("status-sim").textContent =
    simState.charAt(0).toUpperCase() + simState.slice(1) +
    (simStatus?.records_generated ? ` (${simStatus.records_generated})` : "");
  pillSim.className = `status-pill ${simState === "running" ? "warn" : simState === "paused" ? "warn" : ""}`;
}

function renderOverviewKpis(summary) {
  document.getElementById("kpi-total").textContent = summary.total_observations;
  document.getElementById("kpi-source-split").textContent =
    `Historical/CSV: ${summary.historical_observations} | Simulated: ${summary.simulated_observations}`;

  document.getElementById("kpi-health").textContent =
    summary.average_health_indicator != null ? `${summary.average_health_indicator.toFixed(1)}%` : "—";

  const highCrit = summary.high_risk_count + summary.critical_alert_count;
  document.getElementById("kpi-high-crit").textContent = `${highCrit} High/Crit`;
  document.getElementById("kpi-risk-counts").textContent =
    `Low: ${summary.low_risk_count} | Mod: ${summary.moderate_risk_count} | High: ${summary.high_risk_count} | Crit: ${summary.critical_alert_count}`;

  document.getElementById("kpi-alerts").textContent = `${summary.unacknowledged_alerts} Unack`;
  document.getElementById("kpi-last-ts").textContent = summary.last_analysis_timestamp
    ? `Last: ${new Date(summary.last_analysis_timestamp).toLocaleString()}`
    : "Last analysis: None";
  document.getElementById("alert-count-badge").textContent = `${summary.unacknowledged_alerts} Unack`;

  const costDet = document.getElementById("cost-detected");
  if (costDet) {
    costDet.value = String(highCrit);
    recalculateImpact();
  }
}

function renderCharts(summary) {
  const obs = summary.recent_observations || [];
  const hasData = obs.length > 0;
  document.getElementById("overview-empty-state").hidden = hasData;
  document.getElementById("overview-charts").hidden = !hasData;
  if (!hasData || typeof Chart === "undefined") {
    ["riskDist", "riskTrend", "temp", "rpmTorque", "toolWear"].forEach(destroyChart);
    return;
  }

  Chart.defaults.color = "#cbd5e1";
  Chart.defaults.borderColor = "#2b3a55";

  // 1. Risk distribution doughnut
  destroyChart("riskDist");
  const dist = summary.risk_distribution || {};
  state.charts.riskDist = new Chart(document.getElementById("chart-risk-dist"), {
    type: "doughnut",
    data: {
      labels: ["Low", "Moderate", "High", "Critical"],
      datasets: [
        {
          data: [dist.Low || 0, dist.Moderate || 0, dist.High || 0, dist.Critical || 0],
          backgroundColor: [RISK_COLORS.Low, RISK_COLORS.Moderate, RISK_COLORS.High, RISK_COLORS.Critical],
          borderColor: "#131c2e",
          borderWidth: 2,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { position: "bottom" } },
    },
  });

  // 2. Equipment-specific risk trend (only for selected equipment with >=2 chronological records)
  updateEquipmentTrendSelector(obs);
  renderEquipmentTrendChart(obs);

  // Reverse chronological list to oldest->newest for observation index comparisons
  const ordered = [...obs].reverse();
  const labels = ordered.map((o) => `#${o.prediction_id}${o.is_simulated ? "*" : ""}`);

  // 3. Temperature chart (Air Temp, Process Temp, Delta T)
  destroyChart("temp");
  state.charts.temp = new Chart(document.getElementById("chart-temp"), {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Process Temp [K]",
          data: ordered.map((o) => o.sensor_readings["Process temperature [K]"]),
          borderColor: "#f97316",
          backgroundColor: "#f97316",
          tension: 0.2,
          pointRadius: 2,
        },
        {
          label: "Air Temp [K]",
          data: ordered.map((o) => o.sensor_readings["Air temperature [K]"]),
          borderColor: "#38bdf8",
          backgroundColor: "#38bdf8",
          tension: 0.2,
          pointRadius: 2,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
    },
  });

  // 4. Rotational Speed vs Torque scatter colored by risk
  destroyChart("rpmTorque");
  const groups = ["Low", "Moderate", "High", "Critical"].map((cat) => ({
    label: cat,
    data: ordered
      .filter((o) => o.risk_category === cat)
      .map((o) => ({
        x: o.sensor_readings["Rotational speed [rpm]"],
        y: o.sensor_readings["Torque [Nm]"],
        eq: o.equipment_id || `Obs #${o.prediction_id}`,
        sim: o.is_simulated ? " [SIM]" : "",
      })),
    backgroundColor: RISK_COLORS[cat],
    pointRadius: 5,
  }));
  state.charts.rpmTorque = new Chart(document.getElementById("chart-rpm-torque"), {
    type: "scatter",
    data: { datasets: groups },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { title: { display: true, text: "Rotational Speed [rpm]" } },
        y: { title: { display: true, text: "Torque [Nm]" } },
      },
      plugins: {
        tooltip: {
          callbacks: {
            label: (ctx) => {
              const p = ctx.raw;
              return `${ctx.dataset.label} (${p.eq}${p.sim}): ${p.x} rpm, ${p.y} Nm`;
            },
          },
        },
      },
    },
  });

  // 5. Tool wear vs Risk Score scatter
  destroyChart("toolWear");
  const wearDatasets = ["Low", "Moderate", "High", "Critical"].map((cat) => ({
    label: cat,
    data: ordered
      .filter((o) => o.risk_category === cat)
      .map((o) => ({
        x: o.sensor_readings["Tool wear [min]"],
        y: o.model_risk_score,
        eq: o.equipment_id || `Obs #${o.prediction_id}`,
      })),
    backgroundColor: RISK_COLORS[cat],
    pointRadius: 5,
  }));
  state.charts.toolWear = new Chart(document.getElementById("chart-tool-wear"), {
    type: "scatter",
    data: { datasets: wearDatasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { title: { display: true, text: "Tool Wear [min]" } },
        y: { title: { display: true, text: "Model Risk Score" }, min: 0, max: 1 },
      },
    },
  });
}

function updateEquipmentTrendSelector(obs) {
  const select = document.getElementById("trend-equipment-select");
  const counts = {};
  obs.forEach((o) => {
    if (o.equipment_id) {
      counts[o.equipment_id] = (counts[o.equipment_id] || 0) + 1;
    }
  });
  const eligible = Object.entries(counts)
    .filter(([, cnt]) => cnt >= 2)
    .map(([eq]) => eq)
    .sort();

  const prev = select.value;
  select.innerHTML = '<option value="">Select equipment with >= 2 records...</option>';
  eligible.forEach((eq) => {
    const opt = document.createElement("option");
    opt.value = eq;
    opt.textContent = `${eq} (${counts[eq]} records)`;
    select.appendChild(opt);
  });

  if (eligible.includes(prev)) {
    select.value = prev;
  } else if (eligible.length > 0) {
    select.value = eligible[0];
  }
}

function renderEquipmentTrendChart(obs) {
  destroyChart("riskTrend");
  const eq = document.getElementById("trend-equipment-select").value;
  const note = document.getElementById("trend-note");
  if (!eq) {
    note.textContent =
      "Pick an equipment ID with 2+ readings to view its chronological risk trend.";
    return;
  }
  const series = obs
    .filter((o) => o.equipment_id === eq)
    .sort((a, b) => new Date(a.prediction_timestamp) - new Date(b.prediction_timestamp));

  const simFlag = series.some((s) => s.is_simulated);
  note.textContent = simFlag
    ? `Showing chronological synthetic simulation trajectory for ${eq} (${series.length} observations).`
    : `Showing chronological observation sequence for ${eq} (${series.length} observations).`;

  state.charts.riskTrend = new Chart(document.getElementById("chart-risk-trend"), {
    type: "line",
    data: {
      labels: series.map((s) => new Date(s.prediction_timestamp).toLocaleTimeString()),
      datasets: [
        {
          label: `${eq} Risk Score`,
          data: series.map((s) => s.model_risk_score),
          borderColor: simFlag ? "#f59e0b" : "#38bdf8",
          backgroundColor: "rgba(56, 189, 248, 0.15)",
          fill: true,
          tension: 0.25,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: { y: { min: 0, max: 1 } },
    },
  });
}

function renderAlertsFeed(alerts) {
  const container = document.getElementById("alerts-feed");
  if (!alerts || alerts.length === 0) {
    container.innerHTML = '<p class="panel-note">No High or Critical alerts recorded.</p>';
    return;
  }
  container.innerHTML = alerts
    .map(
      (a) => `
      <div class="alert-item ${escapeHtml(a.severity)}">
        <div>
          <h4>${formatRiskBadge(a.severity)} ${escapeHtml(a.title)}</h4>
          <p>${escapeHtml(a.message)} &bull; ${new Date(a.created_at).toLocaleString()}</p>
        </div>
        ${
          a.is_acknowledged
            ? '<span class="panel-badge">Ack</span>'
            : `<button type="button" class="btn btn-secondary btn-sm ack-btn" data-alert-id="${a.alert_id}">Acknowledge</button>`
        }
      </div>`
    )
    .join("");

  container.querySelectorAll(".ack-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await apiJson(`/api/v1/alerts/${btn.dataset.alertId}/acknowledge`, { method: "POST" });
        await refreshDashboard();
      } catch (err) {
        showError(`Failed to acknowledge alert: ${err.message}`);
      }
    });
  });
}

function renderPriorityQueue(queue) {
  const tbody = document.getElementById("priority-tbody");
  if (!queue || queue.length === 0) {
    tbody.innerHTML = '<tr><td colspan="8" class="panel-note">No records in priority queue.</td></tr>';
    return;
  }
  tbody.innerHTML = queue
    .map((item, idx) => {
      const topRec = item.recommendations?.[0]?.suggested_inspection || "Routine monitoring";
      return `
        <tr>
          <td>#${idx + 1}</td>
          <td><strong>${item.priority_score.toFixed(1)}</strong></td>
          <td>${escapeHtml(item.equipment_id || `Obs #${item.observation_id}`)}</td>
          <td>${formatSourceBadge(item)}</td>
          <td>${formatRiskBadge(item.risk_category)}</td>
          <td>${item.model_risk_score.toFixed(4)}</td>
          <td>${item.estimated_health_indicator.toFixed(1)}%</td>
          <td>${escapeHtml(topRec)}</td>
        </tr>`;
    })
    .join("");
}

async function refreshDashboard() {
  clearError();
  const sourceFilter = document.getElementById("source-filter").value;
  try {
    const [health, summary, alerts, simStatus] = await Promise.all([
      apiJson("/health"),
      apiJson(`/api/v1/dashboard/summary?source_filter=${encodeURIComponent(sourceFilter)}`),
      apiJson("/api/v1/alerts?limit=25"),
      apiJson("/api/v1/simulation/status"),
    ]);

    state.summary = summary;
    updateSystemStatus(health, simStatus);
    renderOverviewKpis(summary);
    renderCharts(summary);
    renderAlertsFeed(alerts);
    renderPriorityQueue(summary.maintenance_priority_queue);
    document.getElementById("last-sync-text").textContent = `Last sync: ${new Date().toLocaleTimeString()}`;

    const simText = simStatus.status === "running"
      ? `Running (${simStatus.scenario}) - ${simStatus.records_generated} simulated readings generated.`
      : `Status: ${simStatus.status} (${simStatus.records_generated} generated in last session).`;
    document.getElementById("sim-status-detail").textContent = simText;
  } catch (err) {
    showError(`Backend connection error: ${err.message}`);
  }
}

async function loadHistoryTable() {
  const search = document.getElementById("hist-search").value.trim();
  const risk = document.getElementById("hist-risk").value;
  const sourceFilter = document.getElementById("source-filter").value;

  const params = new URLSearchParams({ limit: "100", offset: "0", sort_by: "created_at", sort_dir: "desc" });
  if (search) params.set("search", search);
  if (risk && risk !== "All") params.set("risk_category", risk);
  if (sourceFilter === "historical") params.set("is_simulated", "false");
  if (sourceFilter === "simulated") params.set("is_simulated", "true");

  try {
    const data = await apiJson(`/api/v1/predictions?${params.toString()}`);
    state.historyItems = data.items || [];
    const tbody = document.getElementById("history-tbody");
    if (state.historyItems.length === 0) {
      tbody.innerHTML = '<tr><td colspan="9">No prediction records match your filters.</td></tr>';
      return;
    }

    tbody.innerHTML = state.historyItems
      .map((item, idx) => {
        const sr = item.sensor_readings || {};
        return `
          <tr class="clickable-row" data-idx="${idx}">
            <td>${item.prediction_id}</td>
            <td>${new Date(item.prediction_timestamp).toLocaleString()}</td>
            <td>${escapeHtml(item.equipment_id || "UNASSIGNED")}</td>
            <td>${formatSourceBadge(item)}</td>
            <td>${escapeHtml(sr["Type"] || "")}</td>
            <td>${sr["Torque [Nm]"]} Nm / ${sr["Rotational speed [rpm]"]} rpm / ${sr["Tool wear [min]"]} m</td>
            <td>${formatRiskBadge(item.risk_category)}</td>
            <td>${item.model_risk_score.toFixed(4)}</td>
            <td>${item.estimated_health_indicator.toFixed(1)}%</td>
          </tr>`;
      })
      .join("");

    tbody.querySelectorAll("tr.clickable-row").forEach((tr) => {
      tr.addEventListener("click", () => {
        const item = state.historyItems[Number(tr.dataset.idx)];
        if (item) renderPredictionDetail(item);
      });
    });
  } catch (err) {
    showError(`Failed to load prediction history: ${err.message}`);
  }
}

function renderPredictionDetail(item) {
  document.getElementById("detail-badge").textContent = `Prediction #${item.prediction_id}`;
  const expHtml = (item.local_explanations || [])
    .slice(0, 4)
    .map(
      (e) =>
        `<li><strong>${escapeHtml(e.feature)}</strong>: ${escapeHtml(e.input_value)} (median ${escapeHtml(e.baseline_value)}) &rarr; risk delta <strong>${e.risk_delta >= 0 ? "+" : ""}${e.risk_delta.toFixed(4)}</strong></li>`
    )
    .join("");

  const recHtml = (item.recommendations || [])
    .map(
      (r) =>
        `<li><strong>[${escapeHtml(r.priority)}]</strong> ${escapeHtml(r.suggested_inspection)}<br><small>${escapeHtml(r.trigger_condition)} &bull; ${escapeHtml(r.threshold_provenance)}</small></li>`
    )
    .join("");

  document.getElementById("prediction-detail-box").innerHTML = `
    <p>${formatRiskBadge(item.risk_category)} ${formatSourceBadge(item)} &nbsp; Risk Score: <strong>${item.model_risk_score.toFixed(4)}</strong> &nbsp;|&nbsp; Est. Health: <strong>${item.estimated_health_indicator.toFixed(1)}%</strong></p>
    <h4>Top Local Feature Risk Drivers</h4>
    <ul>${expHtml || "<li>No local contributions available.</li>"}</ul>
    <h4>Rule-Based Inspection Recommendations</h4>
    <ul>${recHtml}</ul>
  `;
}

async function loadDriftStatus() {
  try {
    const data = await apiJson("/api/v1/drift/status?window=200&include_simulated=false");
    const tbody = document.getElementById("drift-tbody");
    document.getElementById("drift-note").textContent = `${data.note} (Evaluated samples: ${data.sample_count})`;
    if (data.status !== "evaluated") {
      tbody.innerHTML = `<tr><td colspan="7">${escapeHtml(data.note)} (Currently ${data.sample_count} non-simulated records).</td></tr>`;
      return;
    }
    tbody.innerHTML = Object.entries(data.features)
      .map(([feat, stats]) => {
        const cls =
          stats.drift_level === "Significant Drift"
            ? "risk-Critical"
            : stats.drift_level === "Moderate Shift"
            ? "risk-Moderate"
            : "risk-Low";
        return `
          <tr>
            <td>${escapeHtml(feat)}</td>
            <td>${stats.reference_mean} &plusmn; ${stats.reference_std}</td>
            <td>${stats.incoming_mean} &plusmn; ${stats.incoming_std}</td>
            <td>${stats.mean_z_shift}</td>
            <td>${stats.psi.toFixed(4)}</td>
            <td>${stats.ks_p_value.toFixed(4)}</td>
            <td><span class="risk-pill ${cls}">${escapeHtml(stats.drift_level)}</span></td>
          </tr>`;
      })
      .join("");
  } catch (err) {
    showError(`Failed to load drift status: ${err.message}`);
  }
}

async function loadModelPerformance() {
  try {
    const [info, metrics] = await Promise.all([
      apiJson("/api/v1/model/info"),
      apiJson("/api/v1/model/metrics"),
    ]);
    state.modelLoaded = true;

    const test = metrics.held_out_test_metrics || {};
    document.getElementById("model-cal-badge").textContent =
      `Calibration: ${info.calibration || "none"} | Threshold: ${metrics.selected_threshold}`;

    document.getElementById("model-kpis").innerHTML = `
      <article class="kpi-card"><h2>Selected Algorithm</h2><p class="kpi-value">${escapeHtml(metrics.selected_model_family)}</p><p class="kpi-meta">${escapeHtml(info.model_version)}</p></article>
      <article class="kpi-card"><h2>Held-Out Test PR-AUC</h2><p class="kpi-value">${test.pr_auc?.toFixed(4) ?? "—"}</p><p class="kpi-meta">ROC-AUC: ${test.roc_auc?.toFixed(4) ?? "—"}</p></article>
      <article class="kpi-card"><h2>Test Recall / Precision</h2><p class="kpi-value">${((test.recall || 0) * 100).toFixed(1)}% / ${((test.precision || 0) * 100).toFixed(1)}%</p><p class="kpi-meta">F1: ${test.f1_score?.toFixed(4) ?? "—"} | FNR: ${((test.false_negative_rate || 0) * 100).toFixed(1)}%</p></article>
      <article class="kpi-card"><h2>Calibration (Brier / ECE)</h2><p class="kpi-value">${test.brier_score ?? "—"}</p><p class="kpi-meta">10-bin ECE: ${test.ece_10bin ?? "—"}</p></article>
    `;

    const cm = test.confusion_matrix || {};
    document.getElementById("confusion-matrix-box").innerHTML = `
      <p><strong>Held-Out Test Set (n = 2,000, 68 Failures, 1,932 Normal)</strong></p>
      <ul>
        <li>True Negatives (TN): <strong>${cm.tn ?? 0}</strong> &nbsp;|&nbsp; False Positives (FP): <strong>${cm.fp ?? 0}</strong> (FPR: ${((test.false_positive_rate || 0) * 100).toFixed(2)}%)</li>
        <li>False Negatives (FN): <strong>${cm.fn ?? 0}</strong> (FNR: ${((test.false_negative_rate || 0) * 100).toFixed(2)}%) &nbsp;|&nbsp; True Positives (TP): <strong>${cm.tp ?? 0}</strong></li>
      </ul>
      <p class="panel-note">${escapeHtml(info.calibration_note || "")}</p>
    `;

    const valMap = metrics.validation_model_comparison_at_0_5 || {};
    document.getElementById("model-compare-tbody").innerHTML = Object.entries(valMap)
      .map(
        ([name, m]) => `
        <tr>
          <td><strong>${escapeHtml(name)}</strong></td>
          <td>${m.accuracy.toFixed(4)}</td>
          <td>${m.precision.toFixed(4)}</td>
          <td>${m.recall.toFixed(4)}</td>
          <td>${m.f1_score.toFixed(4)}</td>
          <td>${m.roc_auc.toFixed(4)}</td>
          <td><strong>${m.pr_auc.toFixed(4)}</strong></td>
          <td>${m.brier_score.toFixed(5)}</td>
        </tr>`
      )
      .join("");

    const imp = info.global_permutation_importance || [];
    destroyChart("featImp");
    if (typeof Chart !== "undefined" && imp.length > 0) {
      state.charts.featImp = new Chart(document.getElementById("chart-feat-imp"), {
        type: "bar",
        data: {
          labels: imp.map((x) => x.feature),
          datasets: [
            {
              label: "Mean PR-AUC Drop",
              data: imp.map((x) => x.importance_mean),
              backgroundColor: "#38bdf8",
            },
          ],
        },
        options: {
          indexAxis: "y",
          responsive: true,
          maintainAspectRatio: false,
        },
      });
    }
  } catch (err) {
    showError(`Failed to load model metrics: ${err.message}`);
  }
}

function recalculateImpact() {
  const rate = Number(document.getElementById("cost-downtime-hr").value || 0);
  const hrs = Number(document.getElementById("cost-hours").value || 0);
  const insp = Number(document.getElementById("cost-inspection").value || 0);
  const det = Number(document.getElementById("cost-detected").value || 0);

  const avoidedDowntime = det * rate * hrs;
  const inspectionCost = det * insp;
  const netIllustrative = avoidedDowntime - inspectionCost;
  document.getElementById("impact-output").innerHTML = `
    <p><strong>Hypothetical Unplanned Downtime Exposure:</strong> $${avoidedDowntime.toLocaleString()}</p>
    <p><strong>Hypothetical Planned Inspection Cost:</strong> $${inspectionCost.toLocaleString()}</p>
    <p><strong>Net Illustrative Cost Difference:</strong> $${netIllustrative.toLocaleString()}</p>
    <p class="panel-note">Calculated from the user-entered cost assumptions above.</p>
  `;
}

function startSimPolling(intervalMs) {
  stopSimPolling();
  const pollDelay = Math.max(1000, Math.min(4000, intervalMs));
  state.simPollTimer = setInterval(refreshDashboard, pollDelay);
}

function stopSimPolling() {
  if (state.simPollTimer) {
    clearInterval(state.simPollTimer);
    state.simPollTimer = null;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  setupTabs();
  refreshDashboard();

  document.getElementById("btn-refresh").addEventListener("click", refreshDashboard);
  document.getElementById("source-filter").addEventListener("change", refreshDashboard);
  document.getElementById("trend-equipment-select").addEventListener("change", () => {
    if (state.summary) renderEquipmentTrendChart(state.summary.recent_observations || []);
  });

  document.getElementById("btn-export-csv").addEventListener("click", () => {
    window.location.href = "/api/v1/reports/export";
  });

  document.getElementById("btn-hist-filter").addEventListener("click", loadHistoryTable);
  document.getElementById("btn-refresh-drift").addEventListener("click", loadDriftStatus);

  document.getElementById("btn-preset-stress").addEventListener("click", () => {
    document.getElementById("inp-eq").value = "CNC-STRESS-09";
    document.getElementById("inp-type").value = "L";
    document.getElementById("inp-air").value = "303.2";
    document.getElementById("inp-proc").value = "310.7";
    document.getElementById("inp-rpm").value = "1275";
    document.getElementById("inp-torque").value = "64.8";
    document.getElementById("inp-wear").value = "225";
  });

  document.getElementById("quick-predict-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const msg = document.getElementById("quick-predict-msg");
    msg.textContent = "Running prediction...";
    try {
      const payload = {
        equipment_id: document.getElementById("inp-eq").value.trim() || null,
        product_type: document.getElementById("inp-type").value,
        air_temp_k: Number(document.getElementById("inp-air").value),
        process_temp_k: Number(document.getElementById("inp-proc").value),
        rotational_speed_rpm: Number(document.getElementById("inp-rpm").value),
        torque_nm: Number(document.getElementById("inp-torque").value),
        tool_wear_min: Number(document.getElementById("inp-wear").value),
      };
      const res = await apiJson("/api/v1/predict", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      msg.textContent = `Saved Prediction #${res.prediction_id}: ${res.risk_category} (Risk ${res.model_risk_score.toFixed(4)}).`;
      renderPredictionDetail(res);
      await Promise.all([loadHistoryTable(), refreshDashboard()]);
    } catch (err) {
      msg.textContent = `Error: ${err.message}`;
    }
  });

  document.getElementById("btn-sim-start").addEventListener("click", async () => {
    try {
      const intervalMs = Number(document.getElementById("sim-interval").value || 1500);
      await apiJson("/api/v1/simulation/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scenario: document.getElementById("sim-scenario").value,
          equipment_id: document.getElementById("sim-eq").value.trim() || "SIM-MILL-01",
          product_type: document.getElementById("sim-type").value,
          interval_ms: intervalMs,
        }),
      });
      startSimPolling(intervalMs);
      await refreshDashboard();
    } catch (err) {
      showError(`Failed to start simulation: ${err.message}`);
    }
  });

  document.getElementById("btn-sim-pause").addEventListener("click", async () => {
    await apiJson("/api/v1/simulation/pause", { method: "POST" });
    stopSimPolling();
    await refreshDashboard();
  });

  document.getElementById("btn-sim-resume").addEventListener("click", async () => {
    const res = await apiJson("/api/v1/simulation/resume", { method: "POST" });
    startSimPolling(res.interval_ms || 1500);
    await refreshDashboard();
  });

  document.getElementById("btn-sim-stop").addEventListener("click", async () => {
    await apiJson("/api/v1/simulation/stop", { method: "POST" });
    stopSimPolling();
    await refreshDashboard();
  });

  ["cost-downtime-hr", "cost-hours", "cost-inspection"].forEach((id) => {
    document.getElementById(id).addEventListener("input", recalculateImpact);
  });
});
