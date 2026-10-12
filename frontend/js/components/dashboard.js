/**
 * Executive Operations Dashboard Component:
 * Displays system status, ingestion counts, active alerts triage,
 * and ML risk model status.
 */
import { api } from "../api.js";
import { CONFIG } from "../config.js";

export function renderDashboard(container) {
  container.innerHTML = `
    <div class="page-header">
      <div class="eyebrow"><span class="eyebrow-line"></span> EXECUTIVE OVERVIEW</div>
      <h1 class="page-title">Livestock Health & Sensor Telemetry</h1>
      <p class="page-lede">Continuous monitoring of behavioral sensor signals and V1.0 ML-based health-risk indications.</p>
    </div>

    <!-- Mandatory Decision-Support Disclaimer -->
    <div class="disclaimer-banner">
      <div class="disclaimer-icon">⚠️</div>
      <div class="disclaimer-content">
        <strong>VETERINARY & CLINICAL DECISION-SUPPORT:</strong>
        <p>${CONFIG.DECISION_SUPPORT_DISCLAIMER}</p>
      </div>
    </div>

    <!-- Key Metrics Cards -->
    <div class="stats-grid">
      <div class="stat-card mint" id="card-model-status">
        <div class="stat-icon">🛡️</div>
        <div class="stat-meta">
          <div class="stat-label">Production Model</div>
          <div class="stat-value small">${CONFIG.PRODUCTION_MODEL_VERSION}</div>
          <div class="stat-note">Risk Bands: Low &lt; 0.33 | Med 0.33–0.66 | High &ge; 0.66</div>
        </div>
      </div>

      <div class="stat-card amber" id="card-alerts">
        <div class="stat-icon">🔔</div>
        <div class="stat-meta">
          <div class="stat-label">Active Alerts</div>
          <div class="stat-value" id="dash-active-alerts">—</div>
          <div class="stat-note">Pending triage</div>
        </div>
      </div>

      <div class="stat-card blue" id="card-observations">
        <div class="stat-icon">📊</div>
        <div class="stat-meta">
          <div class="stat-label">Activity Observations</div>
          <div class="stat-value" id="dash-obs-count">—</div>
          <div class="stat-note">Recent recorded hours</div>
        </div>
      </div>

      <div class="stat-card violet" id="card-system">
        <div class="stat-icon">⚡</div>
        <div class="stat-meta">
          <div class="stat-label">Backend API Status</div>
          <div class="stat-value small" id="dash-health-status">Checking...</div>
          <div class="stat-note" id="dash-health-note">FastAPI Core</div>
        </div>
      </div>
    </div>

    <!-- Quick Action Workflows -->
    <div class="section-block">
      <div class="section-title">Verified Activity & Prediction Workflows</div>
      <div class="workflow-grid">
        <div class="workflow-card" onclick="window.navigateToTab('ingestion')">
          <div class="workflow-step">STEP 1</div>
          <h3>1. Activity Ingestion</h3>
          <p>Ingest raw hourly observations (IN_ALLEYS, REST, EAT, ACTIVITY_LEVEL) with 1–24 hour validation and provenance preservation.</p>
          <span class="workflow-link">Open Ingestion →</span>
        </div>

        <div class="workflow-card" onclick="window.navigateToTab('features')">
          <div class="workflow-step">STEP 2</div>
          <h3>2. Feature Assembly</h3>
          <p>Compute cow-day aggregates and rolling 7-day historical windows to assemble the exact canonical 24-feature vector.</p>
          <span class="workflow-link">Assemble Features →</span>
        </div>

        <div class="workflow-card" onclick="window.navigateToTab('prediction')">
          <div class="workflow-step">STEP 3</div>
          <h3>3. Health-Risk Prediction</h3>
          <p>Run read-only inference through the immutable V1.0 model to estimate probability of health event in the next 7 days.</p>
          <span class="workflow-link">Predict Risk →</span>
        </div>

        <div class="workflow-card" onclick="window.navigateToTab('alerts')">
          <div class="workflow-step">STEP 4</div>
          <h3>4. Alert Review & Action</h3>
          <p>Triage active alerts, evaluate risk severity bands, record acknowledgements, resolutions, and lifecycle notes.</p>
          <span class="workflow-link">Review Alerts →</span>
        </div>
      </div>
    </div>

    <!-- Recent Alerts and Observations Tables -->
    <div class="split-view">
      <div class="panel">
        <div class="panel-header">
          <h3>Recent Health-Risk Alerts</h3>
          <button class="btn-sm" onclick="window.navigateToTab('alerts')">View All</button>
        </div>
        <div id="dash-recent-alerts" class="panel-body">
          <div class="loading-spinner">Loading alerts...</div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-header">
          <h3>Recent Hourly Observations</h3>
          <button class="btn-sm" onclick="window.navigateToTab('ingestion')">Ingest More</button>
        </div>
        <div id="dash-recent-obs" class="panel-body">
          <div class="loading-spinner">Loading observations...</div>
        </div>
      </div>
    </div>
  `;

  // Fetch real data asynchronously
  loadDashboardData();
}

async function loadDashboardData() {
  // 1. Health check
  try {
    const health = await api.getHealth();
    const statusEl = document.getElementById("dash-health-status");
    const noteEl = document.getElementById("dash-health-note");
    if (health.ok) {
      statusEl.textContent = health.data.status || "Healthy";
      statusEl.className = "stat-value small text-mint";
      noteEl.textContent = `v${health.data.version || "0.1.0"}`;
    } else {
      statusEl.textContent = "Offline";
      statusEl.className = "stat-value small text-rose";
      noteEl.textContent = "Check backend server";
    }
  } catch (e) {
    console.error(e);
  }

  // 2. Alerts count & preview
  try {
    const alertsRes = await api.listAlerts({ page: 1, page_size: 5 });
    const alertsCountEl = document.getElementById("dash-active-alerts");
    const alertsListEl = document.getElementById("dash-recent-alerts");

    if (alertsRes.ok && alertsRes.data) {
      const items = alertsRes.data.items || [];
      const activeCount = items.filter(a => a.status === "active").length;
      alertsCountEl.textContent = activeCount;
      if (items.length === 0) {
        alertsListEl.innerHTML = `<div class="empty-state">No alerts recorded in database.</div>`;
      } else {
        alertsListEl.innerHTML = `
          <table class="data-table">
            <thead>
              <tr>
                <th>Animal</th>
                <th>Risk Band</th>
                <th>Probability</th>
                <th>Status</th>
                <th>Date</th>
              </tr>
            </thead>
            <tbody>
              ${items.map(a => {
                const sev = (a.severity || "").toLowerCase();
                const rl = (a.risk_level || "").toLowerCase();
                let badgeClass = "mint";
                if (sev === "danger" || sev === "high" || rl === "high") badgeClass = "rose";
                else if (sev === "warning" || sev === "moderate" || rl === "medium") badgeClass = "amber";
                const displayBand = (a.risk_level || a.severity || "low").toUpperCase();

                return `
                  <tr>
                    <td><strong>#${a.livestock_id || a.source_cow_id || "N/A"}</strong></td>
                    <td><span class="badge ${badgeClass}">${displayBand}</span></td>
                    <td>${a.risk_probability !== null && a.risk_probability !== undefined ? (a.risk_probability * 100).toFixed(1) + '%' : 'N/A'}</td>
                    <td><span class="status-pill ${a.status}">${a.status}</span></td>
                    <td class="font-mono text-muted">${a.reference_date || "—"}</td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        `;
      }
    } else {
      alertsCountEl.textContent = "0";
      alertsListEl.innerHTML = `<div class="empty-state text-muted">${alertsRes.error || "Login required to view alerts"}</div>`;
    }
  } catch (e) {
    console.error(e);
  }

  // 3. Observations count & preview
  try {
    const obsRes = await api.listObservations({ limit: 5 });
    const obsCountEl = document.getElementById("dash-obs-count");
    const obsListEl = document.getElementById("dash-recent-obs");

    if (obsRes.ok && obsRes.data) {
      const count = obsRes.data.length;
      obsCountEl.textContent = count >= 5 ? "5+ recent" : count;
      if (count === 0) {
        obsListEl.innerHTML = `<div class="empty-state">No observations ingested yet. Click 'Ingest More' to add sample data.</div>`;
      } else {
        obsListEl.innerHTML = `
          <table class="data-table">
            <thead>
              <tr>
                <th>Cow ID</th>
                <th>Date</th>
                <th>Hour</th>
                <th>Act Level</th>
                <th>Quality</th>
              </tr>
            </thead>
            <tbody>
              ${obsRes.data.map(o => `
                <tr>
                  <td><strong>${o.source_cow_id}</strong></td>
                  <td>${o.observation_date}</td>
                  <td class="font-mono">${o.observation_hour} / 24</td>
                  <td class="font-mono">${o.activity_level !== null ? Number(o.activity_level).toFixed(1) : '—'}</td>
                  <td><span class="badge ${o.quality_status === 'accepted' ? 'mint' : 'rose'}">${o.quality_status}</span></td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        `;
      }
    } else {
      obsCountEl.textContent = "—";
      obsListEl.innerHTML = `<div class="empty-state text-muted">${obsRes.error || "Login required to view observations"}</div>`;
    }
  } catch (e) {
    console.error(e);
  }
}
