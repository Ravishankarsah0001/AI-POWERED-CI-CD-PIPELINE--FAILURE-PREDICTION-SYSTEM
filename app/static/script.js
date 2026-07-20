// ════════════════════════════════
//  TABS
// ════════════════════════════════
let lastGithubResults  = null;
let lastGithubRepo     = null;
let lastGithubToken    = null;
let lastJenkinsResults = null;
let lastJenkinsUrl     = null;
let lastJenkinsJob     = null;


// ✅ Polling interval handles
let analyticsInterval = null;
let githubInterval    = null;

function showTab(name) {
  document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
  document.querySelectorAll(".nav-item").forEach(n => n.classList.remove("active"));
  document.getElementById("tab-" + name).classList.add("active");
  document.querySelectorAll(".nav-item").forEach(n => {
    if (n.getAttribute("onclick") === `showTab('${name}')`)
      n.classList.add("active");
  });

  // ✅ Stop all polling when switching away
  clearInterval(analyticsInterval);
  clearInterval(githubInterval);

  if (name === "analytics") {
    loadSummary();
    setTimeout(() => loadAnalyticsCharts(), 80);
    analyticsInterval = setInterval(() => {
      loadSummary();
      loadAnalyticsCharts();
    }, 10000);
  }

  if (name === "insights") {
    loadSummary();
  }

  if (name === "history") { loadAllHistory(); }
  if (name === "models")  { setTimeout(() => loadModelStats(), 80); }
  if (name === "jenkins") { loadJenkins(); }

  if (name === "github") {
    // ✅ Restore last GitHub results on tab switch
    if (lastGithubResults) {
      setTimeout(() => {
        buildGithubCharts(lastGithubResults);
        buildGithubTable(lastGithubResults);
        document.getElementById("github-charts").style.display = "block";
        const failures = lastGithubResults.filter(r => r.probability > 0.5).length;
        const color    = failures > 0 ? "var(--danger)" : "var(--success)";
        document.getElementById("github-result").innerHTML = `
          <span style="color:${color}; font-weight:700;">
            📊 ${failures} of ${lastGithubResults.length} recent runs predicted as FAILURE RISK
          </span>
          <span style="color:var(--muted); font-size:0.82rem; margin-left:12px;">
            Repo: ${lastGithubRepo}
          </span>
          <span id="github-refresh-badge"
                style="color:var(--muted); font-size:0.75rem; margin-left:8px;">
            🔄 auto-refreshing every 30s
          </span>`;
      }, 80);
    }

    // ✅ Auto-refresh GitHub every 30 seconds if a repo is loaded
    if (lastGithubRepo) {
      githubInterval = setInterval(() => {
        if (lastGithubRepo) refreshGitHub(lastGithubToken);
      }, 30000);
    }
  }
}

function loadJenkins() {
  if (lastJenkinsResults) {
    buildJenkinsCharts(lastJenkinsResults);
    buildJenkinsTable(lastJenkinsResults);
    document.getElementById("jenkins-charts").style.display = "block";
  }
}

// ════════════════════════════════
//  CHART INSTANCES
// ════════════════════════════════
let trendChart        = null;
let doughnutChart     = null;
let barChart          = null;
let errorDistChart    = null;
let onboardingCompleted = false;
let githubTrendChart  = null;
let githubDoughChart  = null;
let modelAccChart     = null;
let modelRadarChart   = null;
let jenkinsTrendChart = null;
let jenkinsDoughChart = null;
let modelF1Chart      = null;
let modelPRChart      = null;

function showOnboardingHint() {
  if (onboardingCompleted) return;
  const hint = document.getElementById("onboarding-hint");
  if (!hint) return;
  hint.style.display = "block";
  onboardingCompleted = true;
}

function dismissOnboardingHint() {
  const hint = document.getElementById("onboarding-hint");
  if (!hint) return;
  hint.style.display = "none";
}

Chart.defaults.color           = "#64748b";
Chart.defaults.borderColor     = "#2a2d3e";
Chart.defaults.backgroundColor = "transparent";

async function loadSettings() {
  try {
    const res = await fetch("/settings");
    const data = await res.json();
    const themeSelect = document.getElementById("theme-select");
    const toggle = document.getElementById("auto-refresh-toggle");
    if (themeSelect) themeSelect.value = data.theme || "dark";
    if (toggle) toggle.checked = data.auto_refresh !== false;
    applyTheme(data.theme || "dark");
  } catch (err) {
    console.error("Settings load error:", err);
  }
}

async function saveSettings() {
  try {
    const themeSelect = document.getElementById("theme-select");
    const toggle = document.getElementById("auto-refresh-toggle");
    const payload = {
      theme: themeSelect ? themeSelect.value : "dark",
      auto_refresh: toggle ? toggle.checked : true,
    };
    await fetch("/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    applyTheme(payload.theme);
  } catch (err) {
    console.error("Settings save error:", err);
  }
}

function applyTheme(theme) {
  document.body.classList.toggle("light-theme", theme === "light");
}

// ════════════════════════════════
//  PREDICT
// ════════════════════════════════
window.addEventListener("DOMContentLoaded", () => {
  loadSettings();
  showTab('predict');
  loadSummary();
  loadAnalyticsCharts();
  loadAllHistory();
  loadModelStats();
  setTimeout(() => showOnboardingHint(), 500);
});

async function predict() {
  const error      = document.getElementById("error").value;
  const warning    = document.getElementById("warning").value;
  const dependency = document.getElementById("dependency").value;
  const install    = document.getElementById("install").value;
  const clone      = document.getElementById("clone").value;

  if (error === "" || warning === "" || dependency === "" || install === "") {
    alert("Please fill in all fields");
    return;
  }

  const btn = document.querySelector(".btn-primary");
  btn.textContent = "⏳ Predicting…";
  btn.disabled    = true;

  try {
    const res = await fetch("/predict", {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        error_count:          parseInt(error),
        warning_count:        parseInt(warning),
        dependency_downloads: parseInt(dependency),
        install_steps:        parseInt(install),
        has_git_clone:        parseInt(clone)
      })
    });

    const data = await res.json();
    if (data.error) { alert("Error: " + data.error); return; }
    showResult(data);

  } catch (err) {
    alert("Network error. Is the server running?");
    console.error(err);
  } finally {
    btn.textContent = "⚡ Run Prediction";
    btn.disabled    = false;
  }
}

function showResult(data) {
  document.getElementById("result-placeholder").style.display = "none";
  document.getElementById("result-content").style.display     = "block";

  const prob   = data.probability;
  const isRisk = data.alert === "FAILURE RISK";
  const verdict = document.getElementById("result-verdict");
  verdict.className = "verdict-box " + (isRisk ? "failure" : "success");
  verdict.innerHTML = `
    ${isRisk ? "🔴 FAILURE RISK" : "🟢 PIPELINE SAFE"}
    <div style="font-size:0.85rem; font-weight:400; margin-top:6px; opacity:0.8;">
      Model confidence: ${(Math.max(prob, 1 - prob) * 100).toFixed(1)}%
    </div>`;

  const pct = (prob * 100).toFixed(1);
  document.getElementById("prob-value").textContent = pct + "%";
  document.getElementById("prob-bar").style.width   = pct + "%";

  const bd = data.breakdown || {};
  setBar("error",      bd.error_risk      || 0);
  setBar("warning",    bd.warning_risk    || 0);
  setBar("complexity", bd.complexity_risk || 0);
  setBar("history",    bd.history_risk    || 0);

  const list = document.getElementById("suggestions-list");
  list.innerHTML = "";
  (data.suggestions || []).forEach(s => {
    const div = document.createElement("div");
    div.className = `suggestion-item ${s.level}`;
    div.innerHTML = `
      <div class="suggestion-icon">${s.icon}</div>
      <div>
        <div class="suggestion-title">${s.title}</div>
        <div>${s.message}</div>
      </div>`;
    list.appendChild(div);
  });

  // -----------------------------
  // 🔍 EXPLANATION RENDER (NEW)
  // -----------------------------
  const explanationBox = document.getElementById("explanation-box");
  if (explanationBox) {
    if (data.explanation && data.explanation.length > 0) {
      explanationBox.innerHTML = data.explanation
        .map(e => `
  <div style="display:flex; gap:8px; align-items:flex-start;">
    <span style="color:#f59e0b;">●</span>
    <span>${e}</span>
  </div>
`)
        .join("");
    } else {
      explanationBox.innerHTML = "<div>Pipeline looks stable.</div>";
    }
  }
}

function setBar(id, value) {
  document.getElementById("b-"  + id).style.width = value + "%";
  document.getElementById("bv-" + id).textContent  = value + "%";
}

// ════════════════════════════════
//  SUMMARY STATS
// ════════════════════════════════
async function loadSummary() {
  try {
    const res  = await fetch("/summary");
    const data = await res.json();
    document.getElementById("st-total").textContent    = data.total       || 0;
    document.getElementById("st-failures").textContent = data.failures    || 0;
    document.getElementById("st-safe").textContent     = data.safe        || 0;
    document.getElementById("st-rate").textContent     = (data.failure_rate || 0) + "%";
    document.getElementById("st-avgprob").textContent  = (data.avg_prob   || 0) + "%";

    const riskEl = document.getElementById("insight-risk");
    if (riskEl) {
      riskEl.textContent = data.failure_rate > 50 ? "▲ HIGH" : "▼ LOW";
      riskEl.style.color = data.failure_rate > 50 ? "#fbbf24" : "#34d399";
    }

    const insightsEl = document.getElementById("insights-panel");
    if (insightsEl) {
      const riskLabel = data.failure_rate > 50 ? "elevated" : "controlled";
      let recommendation = data.failure_rate > 50
        ? "Prioritize error remediation and review the highest-risk recent predictions."
        : "Keep monitoring the recent trend and maintain the current stability posture.";
      let recentRunsHtml = '<div style="margin-top:10px; color:var(--muted);">No recent runs recorded yet.</div>';

      try {
        const historyRes = await fetch("/history/all");
        const historyRows = await historyRes.json();
        if (Array.isArray(historyRows) && historyRows.length > 0) {
          const recentRuns = historyRows.slice(0, 3);
          const failures = recentRuns.filter(r => Number(r.prediction) === 1).length;
          if (failures > 0) {
            recommendation = `Recent runs show ${failures} flagged failures; inspect the highest-risk entries first.`;
          } else {
            recommendation = "Recent runs look stable; continue monitoring for drift and threshold shifts.";
          }

          recentRunsHtml = `
            <div style="margin-top:10px; display:flex; flex-direction:column; gap:8px;">
              ${recentRuns.map(run => {
                const risk = Math.round((Number(run.probability) || 0) * 100);
                const badgeColor = Number(run.prediction) === 1 ? "#fb7185" : "#34d399";
                return `
                  <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; padding:8px 10px; border-radius:10px; background:rgba(255,255,255,0.03);">
                    <span style="color:var(--muted); font-size:0.82rem;">${run.timestamp ? new Date(run.timestamp).toLocaleString() : "Recent run"}</span>
                    <span style="color:${badgeColor}; font-weight:700;">${risk}% risk</span>
                  </div>
                `;
              }).join("")}
            </div>
          `;
        }
      } catch (historyErr) {
        console.error("History insight error:", historyErr);
      }

      insightsEl.innerHTML = `
        <div><strong>Current outlook:</strong> failure risk is ${riskLabel} across the latest pipeline runs.</div>
        <div><strong>Recommendation:</strong> ${recommendation}</div>
        <div><strong>Operational note:</strong> the dashboard is tracking ${data.total || 0} recorded runs with ${data.failures || 0} flagged as failures.</div>
        ${recentRunsHtml}
      `;
    }
  } catch (err) {
    console.error("Summary error:", err);
  }

  try {
    const healthRes = await fetch("/health/summary");
    const health = await healthRes.json();
    const healthEl = document.getElementById("health-status");
    if (healthEl) {
      healthEl.textContent = health.status === "ok" ? "● OK" : "● DEGRADED";
      healthEl.style.color = health.status === "ok" ? "#34d399" : "#fbbf24";
    }

    const statusPanel = document.getElementById("system-status-panel");
    if (statusPanel) {
      const checks = health.checks || {};
      statusPanel.innerHTML = `
        <div style="padding:10px 12px; border:1px solid var(--border); border-radius:10px; background:rgba(255,255,255,0.03); min-width:180px;">
          <div style="font-weight:700; margin-bottom:4px;">Application</div>
          <div style="color:${checks.app === 'ok' ? '#34d399' : '#fb7185'}; font-size:0.85rem;">${checks.app || 'unknown'}</div>
        </div>
        <div style="padding:10px 12px; border:1px solid var(--border); border-radius:10px; background:rgba(255,255,255,0.03); min-width:180px;">
          <div style="font-weight:700; margin-bottom:4px;">Database</div>
          <div style="color:${checks.database === 'ok' ? '#34d399' : '#fb7185'}; font-size:0.85rem;">${checks.database || 'unknown'}</div>
        </div>
        <div style="padding:10px 12px; border:1px solid var(--border); border-radius:10px; background:rgba(255,255,255,0.03); min-width:180px;">
          <div style="font-weight:700; margin-bottom:4px;">Model</div>
          <div style="color:${checks.model === 'ok' ? '#34d399' : '#fb7185'}; font-size:0.85rem;">${checks.model || 'unknown'}</div>
        </div>
        <div style="padding:10px 12px; border:1px solid var(--border); border-radius:10px; background:rgba(255,255,255,0.03); min-width:240px;">
          <div style="font-weight:700; margin-bottom:4px;">Message</div>
          <div style="color:var(--muted); font-size:0.82rem;">${health.message || 'No status message'}</div>
        </div>
      `;
    }
  } catch (err) {
    console.error("Health summary error:", err);
  }

  try {
    const feed = document.getElementById("activity-feed");
    if (feed) {
      const activityItems = [
        { title: "Prediction workflow", detail: "Use the prediction form to assess risk before deployment." },
        { title: "Analytics review", detail: "Check the trend and health cards for recent pipeline patterns." },
        { title: "History export", detail: "Use the export button to download a CSV snapshot of your results." },
      ];
      feed.innerHTML = activityItems.map(item => `
        <div style="padding:10px 12px; border:1px solid var(--border); border-radius:10px; background:rgba(255,255,255,0.03);">
          <div style="font-weight:700; margin-bottom:4px;">${item.title}</div>
          <div style="color:var(--muted); font-size:0.82rem;">${item.detail}</div>
        </div>
      `).join("");
    }
  } catch (err) {
    console.error("Activity feed error:", err);
  }

  try {
    const alertsRes = await fetch("/alerts/recent");
    const alerts = await alertsRes.json();
    const alertsList = document.getElementById("alerts-list");
    if (alertsList) {
      if (!Array.isArray(alerts) || alerts.length === 0) {
        alertsList.innerHTML = '<div style="color:var(--muted);">No alerts yet.</div>';
      } else {
        alertsList.innerHTML = alerts.map(a => `
          <div style="padding:10px 12px; border:1px solid var(--border); border-radius:10px; background:rgba(255,255,255,0.03);">
            <div style="font-weight:700; margin-bottom:4px;">${a.title}</div>
            <div style="color:var(--muted); font-size:0.82rem; margin-bottom:4px;">${a.message}</div>
            <div style="color:${a.severity === 'high' ? '#fb7185' : '#fbbf24'}; font-size:0.75rem;">${a.severity.toUpperCase()} • ${a.timestamp}</div>
          </div>
        `).join("");
      }
    }
  } catch (err) {
    console.error("Alerts error:", err);
  }

  try {
    const versionsRes = await fetch("/model/versions");
    const versionsPayload = await versionsRes.json();
    const versionsList = document.getElementById("model-versions-list");
    if (versionsList) {
      const versions = Array.isArray(versionsPayload.versions) ? versionsPayload.versions : [];
      if (versions.length === 0) {
        versionsList.innerHTML = '<div style="color:var(--muted);">No model versions recorded.</div>';
      } else {
        versionsList.innerHTML = versions.map(v => `
          <div style="padding:10px 12px; border:1px solid var(--border); border-radius:10px; background:rgba(255,255,255,0.03);">
            <div style="font-weight:700; margin-bottom:4px;">${v.name}</div>
            <div style="color:var(--muted); font-size:0.82rem;">Version: ${v.version || 'n/a'} • Accuracy: ${v.accuracy ?? 'n/a'} • F1: ${v.f1 ?? 'n/a'}</div>
          </div>
        `).join("");
      }
    }
  } catch (err) {
    console.error("Model versions error:", err);
  }
}

// ════════════════════════════════
//  ANALYTICS CHARTS
// ════════════════════════════════
async function loadAnalyticsCharts() {
  try {
    // ──────────────────────────────────────
    // 1) MAIN ANALYTICS CHARTS (from history)
    // ──────────────────────────────────────
    const histRes = await fetch("/history/all");
    const histRows = await histRes.json();
    
    if (Array.isArray(histRows) && histRows.length > 0) {
      // Extract data for the 4 main analytics charts
      const labels = histRows.map(r => {
        const dt = new Date(r.timestamp);
        return dt.toLocaleTimeString();
      });
      const probs = histRows.map(r => r.probability);
      const errorCounts = histRows.map(r => r.error_count);
      const failures = histRows.filter(r => r.prediction === 1).length;
      const safe = histRows.length - failures;
      
      // Build the 4 charts
      buildTrendChart(labels, probs);
      buildDoughnutChart(failures, safe);
      buildBarChart(probs);
      buildErrorDistChart(errorCounts);
    }

    // ──────────────────────────────────────
    // 2) MATPLOTLIB DIAGNOSTIC CHARTS
    // ──────────────────────────────────────
    // Prefer JSON numeric data for interactive Chart.js rendering.
    const res  = await fetch("/charts/data");
    const data = await res.json();
    const loadingEl = document.getElementById("ml-charts-loading");
    const gridEl = document.getElementById("ml-charts-grid");
    if (!data || data.error) {
      if (loadingEl) loadingEl.textContent = "⚠️ " + (data && data.error ? data.error : "Could not load Matplotlib charts.");
      return;
    }

    // Ensure previous chart canvases are removed
    const chartIds = ["roc","confusion","fi","pr","mc","pd"];
    window.mlChartInstances = window.mlChartInstances || {};
    chartIds.forEach(k => {
      const existing = document.getElementById("canvas-" + k);
      if (existing) existing.remove();
      // hide fallback image if present
      const img = document.getElementById("chart-" + (k === 'fi' ? 'fi' : k === 'mc' ? 'mc' : k === 'pd' ? 'pd' : (k)) );
      if (img) img.style.display = 'none';
    });

    // Helper: create canvas in same parent as image
    function createCanvasFor(id) {
      const img = document.getElementById('chart-' + id);
      const canvas = document.createElement('canvas');
      canvas.id = 'canvas-' + id;
      canvas.style.width = '100%';
      canvas.style.height = '200px';
      img.parentNode.insertBefore(canvas, img);
      return canvas;
    }

    // 1) ROC Curve
    try {
      const c = createCanvasFor('roc');
      const ctx = c.getContext('2d');
      const fpr = data.roc.fpr;
      const tpr = data.roc.tpr;
      const auc = data.roc.auc;
      window.mlChartInstances.roc = new Chart(ctx, {
        type: 'line',
        data: { 
          labels: fpr, 
          datasets: [
            { 
              label: `AUC ${ (auc*100).toFixed(2) }%`, 
              data: tpr, 
              borderColor: '#6c63ff', 
              backgroundColor: 'rgba(108,99,255,0.1)', 
              fill: true,
              borderWidth: 3,
              tension: 0.4,
              pointRadius: 5,
              pointHoverRadius: 7,
              pointBackgroundColor: '#6c63ff',
              pointBorderColor: '#fff',
              pointBorderWidth: 2,
              pointHoverBackgroundColor: '#6c63ff'
            }
          ]
        },
        options: { 
          responsive: true,
          maintainAspectRatio: false,
          animation: { 
            duration: 1200,
            easing: 'easeInOutCubic',
            delay: (ctx) => {
              let delay = 0;
              if (ctx.type === 'data') {
                delay = ctx.dataIndex * 30 + ctx.datasetIndex * 100;
              }
              return Math.min(delay, 200);
            }
          },
          scales: { 
            x: { 
              title: { display: true, text: 'False Positive Rate', font: { size: 12, weight: 'bold' } },
              grid: { color: 'rgba(255,255,255,0.05)' }
            }, 
            y: { 
              title: { display: true, text: 'True Positive Rate', font: { size: 12, weight: 'bold' } },
              min: 0, 
              max: 1,
              grid: { color: 'rgba(255,255,255,0.05)' }
            } 
          },
          plugins: { 
            legend: { display: true, position: 'top' },
            tooltip: { 
              backgroundColor: 'rgba(0,0,0,0.8)',
              titleFont: { size: 13, weight: 'bold' },
              bodyFont: { size: 12 },
              padding: 12,
              displayColors: false,
              callbacks: { 
                label: ctx => `TPR: ${ (ctx.parsed.y*100).toFixed(1) }%`
              } 
            } 
          } 
        }
      });
    } catch(e) { console.error('ROC render error',e); }

    // 2) Confusion matrix (render as four bars for clarity)
    try {
      const c = createCanvasFor('confusion');
      const ctx = c.getContext('2d');
      const cm = data.confusion.matrix.flat();
      window.mlChartInstances.confusion = new Chart(ctx, {
        type: 'bar',
        data: { 
          labels: ['🟢 TN', '🟠 FP', '🟡 FN', '🔴 TP'], 
          datasets: [
            { 
              data: cm, 
              backgroundColor: ['#22c55e', '#f59e0b', '#f59e0b', '#ef4444'],
              borderColor: ['#16a34a', '#d97706', '#d97706', '#dc2626'],
              borderWidth: 2,
              borderRadius: 8,
              hoverBackgroundColor: ['#4ade80', '#fbbf24', '#fbbf24', '#f87171']
            }
          ]
        },
        options: { 
          indexAxis: 'y', 
          responsive: true,
          maintainAspectRatio: false,
          animation: { 
            duration: 1000,
            easing: 'easeInOutQuart',
            delay: (ctx) => ctx.dataIndex * 100
          },
          plugins: {
            legend: { display: false },
            tooltip: { 
              backgroundColor: 'rgba(0,0,0,0.8)',
              titleFont: { size: 13, weight: 'bold' },
              bodyFont: { size: 12 },
              padding: 12,
              callbacks: { 
                label: it => `Count: ${it.parsed.x}`
              } 
            }
          },
          scales: { 
            x: {
              beginAtZero: true,
              grid: { color: 'rgba(255,255,255,0.05)' }
            }
          }
        }
      });
    } catch(e){ console.error('Confusion render', e); }

    // 3) Feature importance
    try {
      const c = createCanvasFor('fi');
      const ctx = c.getContext('2d');
      const names = data.feature_importance.names;
      const vals  = data.feature_importance.importances;
      const maxVal = Math.max(...vals);
      window.mlChartInstances.fi = new Chart(ctx, {
        type: 'bar',
        data: { 
          labels: names.map(n => n.replace(/_/g,' ')), 
          datasets: [
            { 
              data: vals, 
              backgroundColor: vals.map(v => v === maxVal ? '#6c63ff' : '#3b82f6'),
              borderColor: vals.map(v => v === maxVal ? '#5451d4' : '#2563eb'),
              borderWidth: 2,
              borderRadius: 8,
              hoverBackgroundColor: '#8b7aff'
            }
          ]
        },
        options: { 
          indexAxis: 'y', 
          responsive: true,
          maintainAspectRatio: false,
          animation: { 
            duration: 1100,
            easing: 'easeInOutQuint',
            delay: (ctx) => ctx.dataIndex * 80
          },
          plugins: {
            legend: { display: false },
            tooltip: { 
              backgroundColor: 'rgba(0,0,0,0.8)',
              titleFont: { size: 13, weight: 'bold' },
              bodyFont: { size: 12 },
              padding: 12,
              callbacks: { 
                label: it => `Importance: ${it.parsed.x.toFixed(4)}`
              }
            }
          },
          scales: { 
            x: {
              beginAtZero: true,
              grid: { color: 'rgba(255,255,255,0.05)' }
            }
          }
        }
      });
    } catch(e){ console.error('FI render', e); }

    // 4) Precision-Recall curve
    try {
      const c = createCanvasFor('pr');
      const ctx = c.getContext('2d');
      const precision = data.precision_recall.precision;
      const recall = data.precision_recall.recall;
      const ap = data.precision_recall.ap;
      window.mlChartInstances.pr = new Chart(ctx, {
        type: 'line',
        data: { 
          labels: recall, 
          datasets: [
            { 
              label: `AP ${(ap*100).toFixed(2)}%`, 
              data: precision, 
              borderColor: '#22c55e', 
              backgroundColor: 'rgba(34,197,94,0.1)', 
              fill: true,
              borderWidth: 3,
              tension: 0.4,
              pointRadius: 5,
              pointHoverRadius: 7,
              pointBackgroundColor: '#22c55e',
              pointBorderColor: '#fff',
              pointBorderWidth: 2,
              pointHoverBackgroundColor: '#22c55e'
            }
          ]
        },
        options: { 
          responsive: true,
          maintainAspectRatio: false,
          animation: { 
            duration: 1200,
            easing: 'easeInOutCubic',
            delay: (ctx) => {
              let delay = 0;
              if (ctx.type === 'data') {
                delay = ctx.dataIndex * 30 + ctx.datasetIndex * 100;
              }
              return Math.min(delay, 200);
            }
          },
          scales: { 
            x: { 
              title: { display: true, text: 'Recall', font: { size: 12, weight: 'bold' } },
              min: 0, 
              max: 1,
              grid: { color: 'rgba(255,255,255,0.05)' }
            }, 
            y: { 
              title: { display: true, text: 'Precision', font: { size: 12, weight: 'bold' } },
              min: 0, 
              max: 1,
              grid: { color: 'rgba(255,255,255,0.05)' }
            } 
          },
          plugins: { 
            legend: { display: true, position: 'top' },
            tooltip: { 
              backgroundColor: 'rgba(0,0,0,0.8)',
              titleFont: { size: 13, weight: 'bold' },
              bodyFont: { size: 12 },
              padding: 12,
              displayColors: false,
              callbacks: { 
                label: ctx => `Precision: ${ (ctx.parsed.y*100).toFixed(1) }%`
              } 
            } 
          } 
        }
      });
    } catch(e){ console.error('PR render', e); }

    // 5) Model comparison (grouped bar)
    try {
      const c = createCanvasFor('mc');
      const ctx = c.getContext('2d');
      const models = data.model_comparison || {};
      const names = Object.keys(models);
      const accuracy = names.map(n => models[n].accuracy);
      const precision = names.map(n => models[n].precision);
      const recall = names.map(n => models[n].recall);
      
      window.mlChartInstances.mc = new Chart(ctx, {
        type: 'bar',
        data: { 
          labels: names, 
          datasets: [
            { 
              label: 'Accuracy', 
              data: accuracy, 
              backgroundColor: '#6c63ff',
              borderColor: '#5451d4',
              borderWidth: 2,
              borderRadius: 8,
              hoverBackgroundColor: '#8b7aff'
            },
            { 
              label: 'Precision', 
              data: precision, 
              backgroundColor: '#22c55e',
              borderColor: '#16a34a',
              borderWidth: 2,
              borderRadius: 8,
              hoverBackgroundColor: '#4ade80'
            },
            { 
              label: 'Recall', 
              data: recall, 
              backgroundColor: '#3b82f6',
              borderColor: '#1d4ed8',
              borderWidth: 2,
              borderRadius: 8,
              hoverBackgroundColor: '#60a5fa'
            }
          ] 
        },
        options: { 
          responsive: true,
          maintainAspectRatio: false,
          animation: { 
            duration: 1200,
            easing: 'easeInOutQuart',
            delay: (ctx) => ctx.dataIndex * 60 + ctx.datasetIndex * 150
          },
          plugins: {
            legend: { position: 'top', labels: { padding: 15, font: { size: 12, weight: 'bold' } } },
            tooltip: { 
              backgroundColor: 'rgba(0,0,0,0.8)',
              titleFont: { size: 13, weight: 'bold' },
              bodyFont: { size: 12 },
              padding: 12,
              callbacks: { label: ctx => `${ctx.dataset.label}: ${ctx.parsed.y.toFixed(2)}` }
            }
          },
          scales: { 
            y: { 
              beginAtZero: true, 
              max: 100,
              grid: { color: 'rgba(255,255,255,0.05)' }
            },
            x: {
              grid: { display: false }
            }
          } 
        }
      });
    } catch(e){ console.error('MC render', e); }

    // 6) Probability distribution
    try {
      const c = createCanvasFor('pd');
      const ctx = c.getContext('2d');
      const probs = data.probability_dist || [];
      // build buckets
      const buckets = [0,0,0,0,0];
      probs.forEach(p => { const i = Math.min(Math.floor(p*5),4); buckets[i]++; });
      
      window.mlChartInstances.pd = new Chart(ctx, {
        type: 'bar', 
        data: { 
          labels: ['🟢 0-20%', '🟡 20-40%', '🟠 40-60%', '🔶 60-80%', '🔴 80-100%'], 
          datasets: [
            { 
              data: buckets, 
              backgroundColor: ['#22c55e', '#84e1bc', '#f59e0b', '#f97316', '#ef4444'],
              borderColor: ['#16a34a', '#6ee7b7', '#d97706', '#ea580c', '#dc2626'],
              borderWidth: 2,
              borderRadius: 8,
              hoverBackgroundColor: ['#4ade80', '#a7f3d0', '#fbbf24', '#fb923c', '#f87171']
            }
          ]
        },
        options: { 
          responsive: true,
          maintainAspectRatio: false,
          animation: { 
            duration: 1000,
            easing: 'easeInOutQuart',
            delay: (ctx) => ctx.dataIndex * 100
          },
          plugins: {
            legend: { display: false },
            tooltip: { 
              backgroundColor: 'rgba(0,0,0,0.8)',
              titleFont: { size: 13, weight: 'bold' },
              bodyFont: { size: 12 },
              padding: 12,
              callbacks: { 
                label: ctx => `Count: ${ctx.parsed.y}`
              }
            }
          },
          scales: { 
            y: { 
              beginAtZero: true,
              grid: { color: 'rgba(255,255,255,0.05)' }
            },
            x: {
              grid: { display: false }
            }
          }
        }
      });
      
      // enable drill-down on probability bars
      c.setAttribute('role','button');
      c.setAttribute('tabindex','0');
      c.setAttribute('aria-label','Probability distribution chart. Use Enter or Space to filter history by bucket.');
      c.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); const active = {chart: 'pd'}; handleCanvasClickChart(window.mlChartInstances.pd, c, active); } });
      c.onclick = (evt) => handleCanvasClickChart(window.mlChartInstances.pd, c, {chart:'pd'});
    } catch(e){ console.error('PD render', e); }

    if (loadingEl) loadingEl.style.display = 'none';
    if (gridEl) gridEl.style.display = 'grid';
  } catch (e) {
    console.error('loadMatplotlibCharts error', e);
    const loadingEl = document.getElementById("ml-charts-loading");
    if (loadingEl) loadingEl.textContent = "⚠️ Could not load Matplotlib charts.";
  }
}

// 1. Line — Probability Trend
function buildTrendChart(labels, data) {
  const ctx = document.getElementById("trendChart");
  if (!ctx) return;
  if (trendChart) trendChart.destroy();
  trendChart = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [{
        label: "Failure Probability",
        data,
        borderColor:     "#6c63ff",
        backgroundColor: "rgba(108,99,255,0.12)",
        borderWidth: 3,
        tension: 0.4,
        fill: true,
        pointRadius: 5,
        pointHoverRadius: 7,
        pointBackgroundColor: data.map(p => p > 0.5 ? "#ef4444" : "#22c55e"),
        pointBorderColor: "#fff",
        pointBorderWidth: 2,
        pointHoverBorderWidth: 3
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: {
        duration: 1200,
        easing: 'easeInOutCubic',
        delay: (ctx) => ctx.dataIndex * 20
      },
      plugins: { 
        legend: { display: true, position: 'top' },
        tooltip: {
          backgroundColor: 'rgba(0,0,0,0.8)',
          titleFont: { size: 13, weight: 'bold' },
          bodyFont: { size: 12 },
          padding: 12,
          callbacks: { label: ctx => `Probability: ${(ctx.parsed.y * 100).toFixed(1)}%` }
        }
      },
      scales: {
        y: {
          min: 0, max: 1,
          grid: { color: 'rgba(255,255,255,0.05)' },
          ticks: { callback: v => (v * 100).toFixed(0) + "%" }
        },
        x: {
          grid: { display: false }
        }
      }
    }
  });
}

// 2. Doughnut — Failure vs Safe
function buildDoughnutChart(failures, safe) {
  const ctx = document.getElementById("doughnutChart");
  if (!ctx) return;
  if (doughnutChart) doughnutChart.destroy();
  doughnutChart = new Chart(ctx, {
    type: "doughnut",
    data: {
      labels: ["🔴 Failure Risk", "🟢 Safe"],
      datasets: [{
        data: [failures, safe],
        backgroundColor: ["#ef4444", "#22c55e"],
        borderColor: ["#dc2626", "#16a34a"],
        borderWidth: 3,
        hoverOffset: 12,
        hoverBorderWidth: 4
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "65%",
      animation: {
        duration: 1000,
        easing: 'easeInOutQuart'
      },
      plugins: { 
        legend: { position: "bottom", labels: { padding: 15, font: { size: 12, weight: 'bold' } } },
        tooltip: {
          backgroundColor: 'rgba(0,0,0,0.8)',
          titleFont: { size: 13, weight: 'bold' },
          bodyFont: { size: 12 },
          padding: 12,
          callbacks: { label: ctx => `${ctx.label}: ${ctx.parsed} runs (${(ctx.parsed / (failures + safe) * 100).toFixed(1)}%)` }
        }
      }
    }
  });
}

// 3. Bar — Distribution buckets
function buildBarChart(probs) {
  const ctx = document.getElementById("barChart");
  if (!ctx) return;
  if (barChart) barChart.destroy();

  const buckets = [0, 0, 0, 0, 0];
  probs.forEach(p => {
    const i = Math.min(Math.floor(p * 5), 4);
    buckets[i]++;
  });

  barChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels: ["🟢 0-20%", "🟡 20-40%", "🟠 40-60%", "🔶 60-80%", "🔴 80-100%"],
      datasets: [{
        label: "Number of Runs",
        data: buckets,
        backgroundColor: [
          "#22c55e",
          "#84e1bc",
          "#f59e0b",
          "#f97316",
          "#ef4444"
        ],
        borderColor: ["#16a34a", "#6ee7b7", "#d97706", "#ea580c", "#dc2626"],
        borderWidth: 2,
        borderRadius: 8,
        hoverBackgroundColor: ["#4ade80", "#a7f3d0", "#fbbf24", "#fb923c", "#f87171"]
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: {
        duration: 1100,
        easing: 'easeInOutQuart',
        delay: (ctx) => ctx.dataIndex * 100
      },
      plugins: { 
        legend: { display: false },
        tooltip: {
          backgroundColor: 'rgba(0,0,0,0.8)',
          titleFont: { size: 13, weight: 'bold' },
          bodyFont: { size: 12 },
          padding: 12,
          callbacks: { label: ctx => `Runs: ${ctx.parsed.y}` }
        }
      },
      scales: {
        y: { 
          beginAtZero: true, 
          grid: { color: 'rgba(255,255,255,0.05)' },
          ticks: { stepSize: 1 } 
        },
        x: { 
          grid: { display: false },
          title: { display: true, text: "Failure Probability Range", font: { size: 12, weight: 'bold' } } 
        }
      }
    }
  });
}

// 4. Horizontal Bar — Error Count Distribution
function buildErrorDistChart(errors) {
  const ctx = document.getElementById("errorDistChart");
  if (!ctx) return;
  if (errorDistChart) errorDistChart.destroy();

  const counts = {};
  errors.forEach(e => { counts[e] = (counts[e] || 0) + 1; });
  const sorted = Object.keys(counts).sort((a, b) => a - b);

  errorDistChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels: sorted.map(k => `${k} error${k == 1 ? "" : "s"}`),
      datasets: [{
        label: "Run Count",
        data: sorted.map(k => counts[k]),
        backgroundColor: sorted.map(k =>
          k >= 3 ? "#ef4444" :
          k >= 1 ? "#f59e0b" :
                   "#22c55e"
        ),
        borderColor: sorted.map(k =>
          k >= 3 ? "#dc2626" :
          k >= 1 ? "#d97706" :
                   "#16a34a"
        ),
        borderWidth: 2,
        borderRadius: 8,
        hoverBackgroundColor: sorted.map(k =>
          k >= 3 ? "#f87171" :
          k >= 1 ? "#fbbf24" :
                   "#4ade80"
        )
      }]
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      animation: {
        duration: 1000,
        easing: 'easeInOutQuart',
        delay: (ctx) => ctx.dataIndex * 100
      },
      plugins: { 
        legend: { display: false },
        tooltip: {
          backgroundColor: 'rgba(0,0,0,0.8)',
          titleFont: { size: 13, weight: 'bold' },
          bodyFont: { size: 12 },
          padding: 12,
          callbacks: { label: ctx => `Count: ${ctx.parsed.x}` }
        }
      },
      scales: { 
        x: { 
          beginAtZero: true, 
          grid: { color: 'rgba(255,255,255,0.05)' },
          ticks: { stepSize: 1 } 
        },
        y: {
          grid: { display: false }
        }
      }
    }
  });
}

// ════════════════════════════════
//  HISTORY ANALYSER
// ════════════════════════════════
function exportHistoryCSV() {
  window.location.href = "/history/export";
}

async function loadAllHistory() {
  try {
    const res  = await fetch("/history/all");
    let   rows = await res.json();

    if (!Array.isArray(rows)) {
      document.getElementById("history-tbody").innerHTML =
        `<tr><td colspan="9"
          style="text-align:center;color:var(--muted);padding:30px;">
          Error loading history. Try refreshing.
        </td></tr>`;
      document.getElementById("history-count").textContent = "Showing 0 records";
      return;
    }

    // store raw rows for drill-down filtering
    window.lastAllHistoryRows = rows.slice();

    renderHistoryRows(rows);

  } catch (err) {
    console.error("History error:", err);
  }
}


function renderHistoryRows(rows) {
  if (!Array.isArray(rows) || rows.length === 0) {
    document.getElementById("history-tbody").innerHTML =
      `<tr><td colspan="9"
        style="text-align:center;color:var(--muted);padding:30px;">
        No predictions yet. Run a prediction first.
      </td></tr>`;
    document.getElementById("history-count").textContent = "Showing 0 records";
    return;
  }

  let filtered = rows.slice();
  const filterVal = document.getElementById("filter-result").value;
  if (filterVal === "failure") filtered = filtered.filter(r => r.prediction === 1);
  if (filterVal === "safe")    filtered = filtered.filter(r => r.prediction === 0);

  const sortVal = document.getElementById("filter-sort").value;
  if (sortVal === "oldest")  filtered = filtered.slice().reverse();
  if (sortVal === "highest") filtered = filtered.slice().sort((a, b) => b.probability - a.probability);
  if (sortVal === "lowest")  filtered = filtered.slice().sort((a, b) => a.probability - b.probability);

  document.getElementById("history-count").textContent =
    `Showing ${filtered.length} record${filtered.length !== 1 ? "s" : ""}`;

  const tbody = document.getElementById("history-tbody");
  tbody.innerHTML = "";

  filtered.forEach(r => {
    const prob   = parseFloat(r.probability);
    const isRisk = r.prediction === 1;
    const badge  = isRisk
      ? `<span class="badge badge-failure">🔴 FAILURE</span>`
      : `<span class="badge badge-safe">🟢 SAFE</span>`;

    const probColor =
      prob >= 0.8 ? "#ef4444" :
      prob >= 0.5 ? "#f59e0b" :
      prob >= 0.2 ? "#84e1bc" : "#22c55e";

    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td style="color:var(--muted)">${r.id}</td>
      <td style="color:var(--muted);font-size:0.78rem;">${r.timestamp || "—"}</td>
      <td><span style="color:${r.error_count   >= 3 ? "#ef4444" : "var(--text)"}">
        ${r.error_count}</span></td>
      <td><span style="color:${r.warning_count >= 5 ? "#f59e0b" : "var(--text)"}">
        ${r.warning_count}</span></td>
      <td>${r.dependency_downloads}</td>
      <td>${r.install_steps}</td>
      <td>${r.has_git_clone}</td>
      <td><span style="color:${probColor}; font-weight:700;">
        ${(prob * 100).toFixed(1)}%</span></td>
      <td>${badge}</td>`;
    tbody.appendChild(tr);
  });
}

// ════════════════════════════════
//  JENKINS PREDICTION
// ════════════════════════════════
async function predictJenkins() {
  const jenkinsUrl = document.getElementById("jenkins_url").value.trim();
  const jobName    = document.getElementById("job_name").value.trim();
  const user       = document.getElementById("jenkins_user").value.trim();
  const token      = document.getElementById("jenkins_token").value.trim();
  const resultEl   = document.getElementById("jenkins-result");

  if (!jenkinsUrl || !jobName) {
    alert("Please provide a Jenkins URL and Job Name.");
    return;
  }

  resultEl.innerHTML = `<span style="color:var(--muted)">⏳ Fetching Jenkins build data…</span>`;
  document.getElementById("jenkins-charts").style.display = "none";
  lastJenkinsResults = null;

  try {
    const res = await fetch("/jenkins_predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        jenkins_url: jenkinsUrl,
        job_name: jobName,
        user: user || null,
        token: token || null,
      }),
    });
    const data = await res.json();

    if (data.error) {
      resultEl.innerHTML = `<span style="color:var(--danger)">⚠️ ${data.error}</span>`;
      return;
    }

    if (!data.results || data.results.length === 0) {
      resultEl.innerHTML = `<span style="color:var(--warning)">⚠️ No builds found for job '${jobName}'.</span>`;
      return;
    }

    const results = data.results;
    const failures = results.filter(r => r.prediction === 1).length;
    const color = failures > 0 ? "var(--danger)" : "var(--success)";

    resultEl.innerHTML = `
      <span style="color:${color}; font-weight:700;">
        📊 ${failures} of ${results.length} recent builds predicted as FAILURE RISK
      </span>
      <span style="color:var(--muted); font-size:0.82rem; margin-left:12px;">
        Job: ${data.job_name}
      </span>`;

    lastJenkinsResults = results;
    lastJenkinsUrl = data.jenkins_url;
    lastJenkinsJob = data.job_name;

    document.getElementById("jenkins-charts").style.display = "block";
    buildJenkinsCharts(results);
    buildJenkinsTable(results);

  } catch (err) {
    resultEl.innerHTML = `<span style="color:var(--danger)">⚠️ Network error.</span>`;
    console.error(err);
  }
}

function buildJenkinsCharts(results) {
  const labels = results.map(r => r.run_name || "Build");
  const probs = results.map(r => parseFloat(r.probability));

  const ctx1 = document.getElementById("jenkinsTrendChart");
  if (jenkinsTrendChart) jenkinsTrendChart.destroy();
  jenkinsTrendChart = new Chart(ctx1, {
    type: "line",
    data: {
      labels,
      datasets: [{
        label: "Failure Probability",
        data: probs,
        borderColor: "#3b82f6",
        backgroundColor: "rgba(59,130,246,0.08)",
        borderWidth: 2,
        tension: 0.4,
        fill: true,
        pointRadius: 6,
        pointBackgroundColor: probs.map(p => p > 0.5 ? "#ef4444" : "#22c55e")
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      scales: { y: { min: 0, max: 1, ticks: { callback: v => (v * 100).toFixed(0) + "%" } } }
    }
  });

  const statusCounts = {};
  results.forEach(r => {
    const s = r.conclusion || "unknown";
    statusCounts[s] = (statusCounts[s] || 0) + 1;
  });

  const statusColors = { success: "#22c55e", failure: "#ef4444", cancelled: "#f59e0b", in_progress: "#3b82f6", unknown: "#64748b" };

  const ctx2 = document.getElementById("jenkinsDoughnutChart");
  if (jenkinsDoughChart) jenkinsDoughChart.destroy();
  jenkinsDoughChart = new Chart(ctx2, {
    type: "doughnut",
    data: {
      labels: Object.keys(statusCounts),
      datasets: [{
        data: Object.values(statusCounts),
        backgroundColor: Object.keys(statusCounts).map(k => statusColors[k] || "#94a3b8"),
        borderWidth: 2, hoverOffset: 8
      }]
    },
    options: { responsive: true, maintainAspectRatio: false, cutout: "60%", plugins: { legend: { position: "bottom" } } }
  });
}

function buildJenkinsTable(results) {
  const tbody = document.getElementById("jenkins-tbody");
  tbody.innerHTML = "";
  results.forEach((r, i) => {
    const prob = parseFloat(r.probability);
    const isRisk = r.prediction === 1;
    const badge = isRisk ? `<span class="badge badge-failure">🔴 FAILURE</span>` : `<span class="badge badge-safe">🟢 SAFE</span>`;
    const statusBadge =
      r.conclusion === "success" ? `<span class="badge badge-safe">${r.conclusion}</span>`
      : r.conclusion === "failure" ? `<span class="badge badge-failure">${r.conclusion}</span>`
      : `<span class="badge badge-unknown">${r.conclusion || "unknown"}</span>`;

    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td style="color:var(--muted)">${i + 1}</td>
      <td>${r.run_name || "Build"}</td>
      <td>${statusBadge}</td>
      <td style="font-weight:700; color:${isRisk ? "#ef4444" : "#22c55e"}">
        ${(prob * 100).toFixed(1)}%
      </td>
      <td>${badge}</td>`;
    tbody.appendChild(tr);
  });
}

// ════════════════════════════════
//  GITHUB PREDICTION
// ════════════════════════════════
async function predictGitHub() {
  const repo     = document.getElementById("repo").value.trim();
  const token = document.getElementById("token").value.trim();
  const resultEl = document.getElementById("github-result");

  if (!repo) {
    alert("Please enter a repository (e.g. tensorflow/tensorflow)");
    return;
  }
  if (!repo.includes("/")) {
    alert("Format must be owner/repo  (e.g. tensorflow/tensorflow)");
    return;
  }

  // ✅ Stop any existing GitHub polling before new fetch
  clearInterval(githubInterval);

  resultEl.innerHTML =
    `<span style="color:var(--muted)">⏳ Fetching GitHub workflow data…</span>`;
  document.getElementById("github-charts").style.display = "none";
  lastGithubResults = null;
  lastGithubRepo    = null;
  lastGithubToken   = token;

  await fetchGithubData(repo, token);

  // ✅ Start real-time polling every 30 seconds
  githubInterval = setInterval(() => refreshGitHub(token), 30000);
}

// ── Shared fetch used by both initial load and polling ──
async function fetchGithubData(repo, token = null) {
  const resultEl = document.getElementById("github-result");
  try {
    const res  = await fetch("/github_predict", {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        repo: repo,
        token: token || null
      })
    });
    const data = await res.json();

    if (data.error) {
      resultEl.innerHTML =
        `<span style="color:var(--danger)">⚠️ ${data.error}</span>`;
      clearInterval(githubInterval);
      return;
    }

    if (!data.results || data.results.length === 0) {
      resultEl.innerHTML =
        `<span style="color:var(--warning)">⚠️ No workflow runs found.</span>`;
      return;
    }

    const results  = data.results;
    const failures = results.filter(r => r.probability > 0.5).length;
    const color    = failures > 0 ? "var(--danger)" : "var(--success)";
    const now      = new Date().toLocaleTimeString();

    resultEl.innerHTML = `
      <span style="color:${color}; font-weight:700;">
        📊 ${failures} of ${results.length} recent runs predicted as FAILURE RISK
      </span>
      <span style="color:var(--muted); font-size:0.82rem; margin-left:12px;">
        Repo: ${data.repo}
      </span>
      <span style="color:var(--muted); font-size:0.75rem; margin-left:12px;">
        🔄 Last updated: ${now} · auto-refreshing every 30s
      </span>`;

    // ✅ Store for tab persistence and polling
    lastGithubResults = results;
    lastGithubRepo    = data.repo;

    document.getElementById("github-charts").style.display = "block";
    buildGithubCharts(results);
    buildGithubTable(results);

  } catch (err) {
    resultEl.innerHTML =
      `<span style="color:var(--danger)">⚠️ Network error.</span>`;
    console.error(err);
  }
}

// ✅ Silent background refresh — no loading spinner
async function refreshGitHub(token = null) {
  if (!lastGithubRepo) return;
  await fetchGithubData(lastGithubRepo,token);
}

function buildGithubCharts(results) {
  const labels = results.map(r => r.run_name || "Run");
  const probs  = results.map(r => parseFloat(r.probability));

  const ctx1 = document.getElementById("githubTrendChart");
  if (githubTrendChart) githubTrendChart.destroy();
  githubTrendChart = new Chart(ctx1, {
    type: "line",
    data: {
      labels,
      datasets: [{
        label: "Failure Probability",
        data: probs,
        borderColor:     "#f59e0b",
        backgroundColor: "rgba(245,158,11,0.08)",
        borderWidth: 2,
        tension: 0.4,
        fill: true,
        pointRadius: 6,
        pointBackgroundColor: probs.map(p => p > 0.5 ? "#ef4444" : "#22c55e")
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        y: {
          min: 0, max: 1,
          ticks: { callback: v => (v * 100).toFixed(0) + "%" }
        }
      }
    }
  });

  const statusCounts = {};
  results.forEach(r => {
    const s = r.conclusion || r.status || "unknown";
    statusCounts[s] = (statusCounts[s] || 0) + 1;
  });

  const statusColors = {
    success:   "#22c55e",
    failure:   "#ef4444",
    cancelled: "#f59e0b",
    skipped:   "#64748b",
    unknown:   "#94a3b8",
  };

  const ctx2 = document.getElementById("githubDoughnutChart");
  if (githubDoughChart) githubDoughChart.destroy();
  githubDoughChart = new Chart(ctx2, {
    type: "doughnut",
    data: {
      labels: Object.keys(statusCounts),
      datasets: [{
        data: Object.values(statusCounts),
        backgroundColor: Object.keys(statusCounts).map(
          k => statusColors[k] || "#94a3b8"
        ),
        borderWidth: 2,
        hoverOffset: 8
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "60%",
      plugins: { legend: { position: "bottom" } }
    }
  });
}

function buildGithubTable(results) {
  const tbody = document.getElementById("github-tbody");
  tbody.innerHTML = "";
  results.forEach((r, i) => {
    const prob   = parseFloat(r.probability);
    const isRisk = prob > 0.5;
    const badge  = isRisk
      ? `<span class="badge badge-failure">🔴 FAILURE</span>`
      : `<span class="badge badge-safe">🟢 SAFE</span>`;

    const statusBadge =
      r.conclusion === "success"
        ? `<span class="badge badge-safe">${r.conclusion}</span>`
      : r.conclusion === "failure"
        ? `<span class="badge badge-failure">${r.conclusion}</span>`
        : `<span class="badge badge-unknown">
            ${r.conclusion || r.status || "unknown"}
           </span>`;

    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td style="color:var(--muted)">${i + 1}</td>
      <td>${r.run_name || "Workflow Run"}</td>
      <td>${statusBadge}</td>
      <td style="font-weight:700; color:${isRisk ? "#ef4444" : "#22c55e"}">
        ${(prob * 100).toFixed(1)}%
      </td>
      <td>${badge}</td>`;
    tbody.appendChild(tr);
  });
}

// ════════════════════════════════
//  MODEL STATS
// ════════════════════════════════
async function loadModelStats() {
  try {
    const mlLoading = document.getElementById("ml-charts-loading");
    const mlGrid = document.getElementById("ml-charts-grid");
    if (mlLoading) {
      mlLoading.style.display = "block";
      mlLoading.textContent = "⏳ Generating charts…";
    }
    if (mlGrid) mlGrid.style.display = "none";

    const res  = await fetch("/model-stats");
    const data = await res.json();

    if (data.error) {
      document.getElementById("model-error").style.display   = "block";
      document.getElementById("model-content").style.display = "none";
      return;
    }

    document.getElementById("m-best").textContent     = data.best_model     || "—";
    document.getElementById("m-acc").textContent      = (data.best_accuracy || 0) + "%";
    document.getElementById("m-dataset").textContent  = data.dataset_size   || "—";
    document.getElementById("m-failrate").textContent = (data.failure_rate  || 0) + "%";

    const models     = data.models || {};
    const names      = Object.keys(models);
    const shortNames = names.map(n =>
      n.replace("Random Forest",       "RF")
       .replace("Logistic Regression", "LR")
       .replace("Decision Tree",       "DT")
       .replace("Gradient Boosting",   "GB")
    );

    const accuracy  = names.map(n => models[n].accuracy);
    const precision = names.map(n => models[n].precision);
    const recall    = names.map(n => models[n].recall);
    const f1        = names.map(n => models[n].f1_score);

    // 1 ── Bar: Accuracy
    const ctx1 = document.getElementById("modelAccChart");
    if (modelAccChart) modelAccChart.destroy();
    modelAccChart = new Chart(ctx1, {
      type: "bar",
      data: {
        labels: shortNames,
        datasets: [{
          label: "Accuracy (%)",
          data: accuracy,
          backgroundColor: names.map(n =>
            n === data.best_model
              ? "rgba(108,99,255,0.85)"
              : "rgba(108,99,255,0.35)"
          ),
          borderColor:  "#6c63ff",
          borderWidth:  2,
          borderRadius: 8
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { y: { min: 0, max: 100, ticks: { callback: v => v + "%" } } }
      }
    });

    // 2 ── Radar: All metrics
    const ctx2 = document.getElementById("modelRadarChart");
    if (modelRadarChart) modelRadarChart.destroy();
    const radarColors = [
      "rgba(108,99,255,0.5)",
      "rgba(34,197,94,0.5)",
      "rgba(245,158,11,0.5)",
      "rgba(239,68,68,0.5)"
    ];
    modelRadarChart = new Chart(ctx2, {
      type: "radar",
      data: {
        labels: ["Accuracy", "Precision", "Recall", "F1 Score"],
        datasets: names.map((n, i) => ({
          label: shortNames[i],
          data: [
            models[n].accuracy,
            models[n].precision,
            models[n].recall,
            models[n].f1_score
          ],
          backgroundColor: radarColors[i],
          borderColor:     radarColors[i].replace("0.5", "1"),
          borderWidth: 2,
          pointRadius: 4
        }))
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          r: {
            min: 0, max: 100,
            ticks: { stepSize: 20, callback: v => v + "%" }
          }
        },
        plugins: { legend: { position: "bottom" } }
      }
    });

    // 3 ── Horizontal Bar: F1 Ranking
    const sorted = names
      .map((n, i) => ({ name: shortNames[i], f1: models[n].f1_score }))
      .sort((a, b) => b.f1 - a.f1);

    const ctx3 = document.getElementById("modelF1Chart");
    if (modelF1Chart) modelF1Chart.destroy();
    modelF1Chart = new Chart(ctx3, {
      type: "bar",
      data: {
        labels: sorted.map(s => s.name),
        datasets: [{
          label: "F1 Score (%)",
          data:  sorted.map(s => s.f1),
          backgroundColor: [
            "rgba(108,99,255,0.85)",
            "rgba(108,99,255,0.6)",
            "rgba(108,99,255,0.4)",
            "rgba(108,99,255,0.25)"
          ],
          borderRadius: 6,
          borderWidth:  0
        }]
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { x: { min: 0, max: 100, ticks: { callback: v => v + "%" } } }
      }
    });

    // 4 ── Grouped Bar: Precision vs Recall
    const ctx4 = document.getElementById("modelPRChart");
    if (modelPRChart) modelPRChart.destroy();
    modelPRChart = new Chart(ctx4, {
      type: "bar",
      data: {
        labels: shortNames,
        datasets: [
          {
            label: "Precision (%)",
            data: precision,
            backgroundColor: "rgba(34,197,94,0.7)",
            borderColor:     "#22c55e",
            borderWidth:  2,
            borderRadius: 4
          },
          {
            label: "Recall (%)",
            data: recall,
            backgroundColor: "rgba(59,130,246,0.7)",
            borderColor:     "#3b82f6",
            borderWidth:  2,
            borderRadius: 4
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "bottom" } },
        scales: { y: { min: 0, max: 100, ticks: { callback: v => v + "%" } } }
      }
    });

    if (typeof loadMatplotlibCharts === "function") {
      await loadMatplotlibCharts();
    }

  } catch (err) {
    console.error("Model stats error:", err);
    const mlLoading = document.getElementById("ml-charts-loading");
    if (mlLoading) {
      mlLoading.style.display = "block";
      mlLoading.textContent = "⚠️ Could not load model diagnostics.";
    }
  }
}

// -----------------------------
// Helper utilities: drill-down, export
// -----------------------------
// Generic handler when a chart canvas is clicked. Supports probability distribution (pd) drill-down.
function handleCanvasClickChart(chartInstance, canvasEl, opts={}){
  try{
    if (!chartInstance) return;
    if (opts && opts.chart === 'pd'){
      // accessibility-friendly prompt fallback
      const bucket = prompt('Enter bucket index 0..4 to filter history (0 = 0-20%, 4 = 80-100%)');
      const idx = parseInt(bucket);
      if (isNaN(idx) || idx < 0 || idx > 4) return;
      applyProbabilityBucketFilter(idx);
    }
  }catch(e){console.error('handleCanvasClickChart error',e)}
}

function applyProbabilityBucketFilter(idx){
  fetch('/history/all').then(r=>r.json()).then(rows=>{
    if (!Array.isArray(rows)) return;
    const buckets = [ [0,0.2], [0.2,0.4], [0.4,0.6], [0.6,0.8], [0.8,1.01] ];
    const range = buckets[idx];
    const filtered = rows.filter(r=> {
      const p = parseFloat(r.probability);
      return p >= range[0] && p < range[1];
    });
    renderHistoryRows(filtered);
    showTab('history');
  }).catch(err=>console.error('applyProbabilityBucketFilter',err));
}

// Utility: download canvas PNG
function downloadCanvasPNG(canvasId, filename){
  const c = document.getElementById(canvasId);
  if (!c) return;
  const url = c.toDataURL('image/png');
  const a = document.createElement('a');
  a.href = url;
  a.download = filename || 'chart.png';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

// Utility: export arrays to CSV and trigger download
function exportCSV(filename, headers, rows){
  const lines = [];
  if (headers && headers.length) lines.push(headers.join(','));
  rows.forEach(r=>{ lines.push(r.map(cell => typeof cell === 'string' ? '"'+cell.replace(/"/g,'""')+'"' : cell).join(',')); });
  const blob = new Blob([lines.join('\n')], {type:'text/csv;charset=utf-8;'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = filename || 'data.csv'; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
}

function exportChartData(chartKey){
  fetch('/charts/data').then(r=>r.json()).then(data=>{
    if (!data) return;
    if (chartKey === 'roc'){
      const fpr = data.roc.fpr || [];
      const tpr = data.roc.tpr || [];
      const rows = fpr.map((v,i)=>[v, tpr[i] || '']);
      exportCSV('roc.csv', ['fpr','tpr'], rows);
    } else if (chartKey === 'confusion'){
      const labels = ['TN','FP','FN','TP'];
      const vals = (data.confusion && data.confusion.matrix && data.confusion.matrix.flat()) || [];
      const rows = labels.map((l,i)=>[l, vals[i] || 0]);
      exportCSV('confusion.csv', ['label','value'], rows);
    } else if (chartKey === 'fi'){
      const names = (data.feature_importance && data.feature_importance.names) || [];
      const vals  = (data.feature_importance && data.feature_importance.importances) || [];
      const rows = names.map((n,i)=>[n, vals[i] || 0]);
      exportCSV('feature_importance.csv', ['feature','importance'], rows);
    } else if (chartKey === 'pr'){
      const recall = (data.precision_recall && data.precision_recall.recall) || [];
      const precision = (data.precision_recall && data.precision_recall.precision) || [];
      const rows = recall.map((r,i)=>[r, precision[i] || '']);
      exportCSV('precision_recall.csv', ['recall','precision'], rows);
    } else if (chartKey === 'mc'){
      const models = data.model_comparison || {};
      const rows = Object.keys(models).map(m=>[m, models[m].accuracy || 0, models[m].precision || 0, models[m].recall || 0]);
      exportCSV('model_comparison.csv', ['model','accuracy','precision','recall'], rows);
    } else if (chartKey === 'pd'){
      const probs = data.probability_dist || [];
      const rows = probs.map(p=>[p]);
      exportCSV('probability_distribution.csv', ['probability'], rows);
    }
  }).catch(err=>console.error('exportChartData',err));
}

// ════════════════════════════════
//  ON LOAD
// ════════════════════════════════
window.onload = () => {
  loadSummary();
  setTimeout(() => loadAnalyticsCharts(), 80);
};