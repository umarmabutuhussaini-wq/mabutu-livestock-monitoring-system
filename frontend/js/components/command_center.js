/**
 * Herd Health Command Center (Feature #1)
 * High-level executive monitoring dashboard displaying real aggregate data.
 * Adheres strictly to non-diagnostic decision support standards.
 */
import { api } from "../api.js";
import { auth } from "../auth.js";
import { CONFIG } from "../config.js";

export const CommandCenter = {
  container: null,
  currentFarmId: null,

  async render(container) {
    this.container = container;
    container.innerHTML = `
      <div class="page-header flex-between mb-4">
        <div>
          <h1 class="page-title">Herd Health Command Center</h1>
          <p class="text-sm text-secondary">
            Prospective health-risk telemetry, alert triaging, and real herd status.
          </p>
        </div>
        <div class="command-filters flex-row gap-2">
          <select id="cc-farm-filter" class="form-select text-sm" aria-label="Farm Filter">
            <option value="">All Scoped Farms</option>
            <option value="1">Alpha Dairy Farm (FR-01)</option>
            <option value="2">Bravo Research Facility (FR-02)</option>
          </select>
          <button id="cc-refresh-btn" class="btn btn-secondary btn-sm" title="Refresh Telemetry">
            <span>↻ Refresh</span>
          </button>
        </div>
      </div>

      <!-- Non-diagnostic disclaimer banner -->
      <div class="notice-banner mb-4">
        <span class="badge badge-warning">DECISION SUPPORT NOTICE</span>
        <span class="text-xs text-secondary ml-2">
          Outputs represent prospective probabilistic risk signals derived from collar accelerometry and records. Not an autonomous clinical diagnosis.
        </span>
      </div>

      <div id="cc-metrics-grid" class="metrics-grid mb-4">
        <div class="card metric-card skeleton"><div class="skeleton-line"></div></div>
        <div class="card metric-card skeleton"><div class="skeleton-line"></div></div>
        <div class="card metric-card skeleton"><div class="skeleton-line"></div></div>
        <div class="card metric-card skeleton"><div class="skeleton-line"></div></div>
      </div>

      <div class="grid grid-2 mb-4">
        <!-- Prediction Distribution -->
        <div class="card p-4">
          <div class="card-header flex-between mb-3">
            <h3 class="card-title text-base font-semibold">Prospective Risk Distribution</h3>
            <span class="badge badge-info">V1.0 Decision Engine</span>
          </div>
          <div id="cc-distribution-chart" class="distribution-container">
            <div class="loading-state text-sm text-secondary p-4">Loading model predictions...</div>
          </div>
        </div>

        <!-- Animals Requiring Clinical Review -->
        <div class="card p-4">
          <div class="card-header flex-between mb-3">
            <h3 class="card-title text-base font-semibold">Priority Clinical Review</h3>
            <span class="badge badge-danger">Action Required</span>
          </div>
          <div id="cc-review-list" class="review-list-container">
            <div class="loading-state text-sm text-secondary p-4">Inspecting alert thresholds...</div>
          </div>
        </div>
      </div>

      <!-- Active Alerts & Recent Events -->
      <div class="grid grid-2 mb-4">
        <div class="card p-4">
          <div class="card-header flex-between mb-3">
            <h3 class="card-title text-base font-semibold">Active Telemetry Alerts</h3>
            <a href="#/alerts" class="text-xs text-primary font-medium">View All Alerts &rarr;</a>
          </div>
          <div id="cc-active-alerts-table" class="table-responsive">
            <div class="loading-state text-sm text-secondary p-4">Querying active alarms...</div>
          </div>
        </div>

        <div class="card p-4">
          <div class="card-header flex-between mb-3">
            <h3 class="card-title text-base font-semibold">Recent Health Observations</h3>
            <a href="#/records" class="text-xs text-primary font-medium">Record History &rarr;</a>
          </div>
          <div id="cc-health-events-table" class="table-responsive">
            <div class="loading-state text-sm text-secondary p-4">Fetching recorded observations...</div>
          </div>
        </div>
      </div>
    `;

    this.bindEvents();
    await this.loadData();
  },

  bindEvents() {
    const refreshBtn = document.getElementById("cc-refresh-btn");
    const farmFilter = document.getElementById("cc-farm-filter");

    if (refreshBtn) {
      refreshBtn.addEventListener("click", () => this.loadData());
    }
    if (farmFilter) {
      farmFilter.addEventListener("change", (e) => {
        this.currentFarmId = e.target.value ? parseInt(e.target.value, 10) : null;
        this.loadData();
      });
    }
  },

  async loadData() {
    try {
      const res = await api.getCommandCenter(this.currentFarmId);
      if (!res.ok) {
        this.renderError(res.error || "Failed to load command center telemetry.");
        return;
      }
      this.populateData(res.data);
    } catch (err) {
      this.renderError(err.message || "Network error loading command center.");
    }
  },

  populateData(data) {
    // 1. Metric Cards
    const metricsGrid = document.getElementById("cc-metrics-grid");
    if (metricsGrid) {
      metricsGrid.innerHTML = `
        <div class="card metric-card">
          <div class="metric-label">Monitored Herd Size</div>
          <div class="metric-value font-mono">${data.total_animals || 0}</div>
          <div class="metric-sub text-xs text-secondary">Registered Livestock</div>
        </div>
        <div class="card metric-card ${data.active_alerts_count > 0 ? 'border-warning' : ''}">
          <div class="metric-label">Active Alerts</div>
          <div class="metric-value font-mono text-warning">${data.active_alerts_count || 0}</div>
          <div class="metric-sub text-xs text-secondary">Pending Resolution</div>
        </div>
        <div class="card metric-card ${data.anomalies_count > 0 ? 'border-danger' : ''}">
          <div class="metric-label">Recorded Anomalies</div>
          <div class="metric-value font-mono text-danger">${data.anomalies_count || 0}</div>
          <div class="metric-sub text-xs text-secondary">Abnormal Observations</div>
        </div>
        <div class="card metric-card">
          <div class="metric-label">Animals Under Review</div>
          <div class="metric-value font-mono text-primary">${(data.animals_requiring_review || []).length}</div>
          <div class="metric-sub text-xs text-secondary">High Risk / Alert Triggers</div>
        </div>
      `;
    }

    // 2. Risk Distribution
    const distContainer = document.getElementById("cc-distribution-chart");
    if (distContainer) {
      const dist = data.prediction_distribution || { low: 0, moderate: 0, high: 0 };
      const total = dist.low + dist.moderate + dist.high;
      if (total === 0) {
        distContainer.innerHTML = `<div class="empty-state p-4 text-center text-sm text-secondary">No recorded prospective predictions yet.</div>`;
      } else {
        const pLow = Math.round((dist.low / total) * 100);
        const pMod = Math.round((dist.moderate / total) * 100);
        const pHigh = Math.round((dist.high / total) * 100);

        distContainer.innerHTML = `
          <div class="dist-bars flex-col gap-3">
            <div class="dist-row">
              <div class="flex-between text-xs mb-1">
                <span class="text-success font-medium">Low Risk (&le; 0.33)</span>
                <span class="font-mono">${dist.low} cows (${pLow}%)</span>
              </div>
              <div class="progress-track"><div class="progress-bar bg-success" style="width: ${pLow}%"></div></div>
            </div>
            <div class="dist-row">
              <div class="flex-between text-xs mb-1">
                <span class="text-warning font-medium">Moderate Risk (0.33 &ndash; 0.66)</span>
                <span class="font-mono">${dist.moderate} cows (${pMod}%)</span>
              </div>
              <div class="progress-track"><div class="progress-bar bg-warning" style="width: ${pMod}%"></div></div>
            </div>
            <div class="dist-row">
              <div class="flex-between text-xs mb-1">
                <span class="text-danger font-medium">High Risk (&gt; 0.66)</span>
                <span class="font-mono">${dist.high} cows (${pHigh}%)</span>
              </div>
              <div class="progress-track"><div class="progress-bar bg-danger" style="width: ${pHigh}%"></div></div>
            </div>
          </div>
          <div class="text-xs text-secondary mt-3">
            Calibrated against longitudinal triaxial accelerometer metrics. Refreshed daily.
          </div>
        `;
      }
    }

    // 3. Priority Review List
    const reviewList = document.getElementById("cc-review-list");
    if (reviewList) {
      const animals = data.animals_requiring_review || [];
      if (animals.length === 0) {
        reviewList.innerHTML = `<div class="empty-state p-4 text-center text-sm text-success">✓ No animals currently flagged for emergency clinical review.</div>`;
      } else {
        reviewList.innerHTML = `
          <ul class="animal-flag-list divide-y divide-border">
            ${animals.map(a => `
              <li class="py-2 flex-between hover-bg-subtle px-2 rounded">
                <div>
                  <a href="#/animals?id=${a.id}" class="font-semibold text-sm text-primary hover-underline">
                    ${escapeHtml(a.animal_id)}
                  </a>
                  <span class="text-xs text-secondary ml-2">${escapeHtml(a.breed || a.species)}</span>
                </div>
                <div class="flex-row gap-2">
                  <span class="badge ${a.health_status === 'sick' ? 'badge-danger' : 'badge-warning'} text-xs">
                    ${escapeHtml(a.health_status || 'Under Observation')}
                  </span>
                  <button class="btn btn-xs btn-outline btn-timeline" data-id="${a.id}">Timeline</button>
                </div>
              </li>
            `).join('')}
          </ul>
        `;

        reviewList.querySelectorAll(".btn-timeline").forEach(btn => {
          btn.addEventListener("click", () => {
            const id = btn.dataset.id;
            window.location.hash = `#/timeline?id=${id}`;
          });
        });
      }
    }

    // 4. Active Alerts Table
    const alertsTable = document.getElementById("cc-active-alerts-table");
    if (alertsTable) {
      const alerts = data.recent_alerts || [];
      if (alerts.length === 0) {
        alertsTable.innerHTML = `<div class="empty-state p-4 text-center text-sm text-secondary">No recorded active alerts.</div>`;
      } else {
        alertsTable.innerHTML = `
          <table class="data-table text-xs">
            <thead>
              <tr>
                <th>Severity</th>
                <th>Animal ID</th>
                <th>Type</th>
                <th>Trigger Message</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              ${alerts.map(al => `
                <tr>
                  <td><span class="badge badge-${al.severity === 'critical' ? 'danger' : (al.severity === 'high' ? 'warning' : 'info')}">${al.severity}</span></td>
                  <td class="font-mono"><a href="#/timeline?id=${al.animal_id}">${al.animal_id}</a></td>
                  <td>${escapeHtml(al.alert_type)}</td>
                  <td class="text-truncate max-w-xs">${escapeHtml(al.message)}</td>
                  <td>
                    <button class="btn btn-xs btn-secondary btn-ack" data-id="${al.id}">Acknowledge</button>
                  </td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        `;

        alertsTable.querySelectorAll(".btn-ack").forEach(b => {
          b.addEventListener("click", async () => {
            b.disabled = true;
            await api.acknowledgeAlert(b.dataset.id);
            this.loadData();
          });
        });
      }
    }

    // 5. Recent Health Events Table
    const eventsTable = document.getElementById("cc-health-events-table");
    if (eventsTable) {
      const events = data.recent_health_events || [];
      if (events.length === 0) {
        eventsTable.innerHTML = `<div class="empty-state p-4 text-center text-sm text-secondary">No recorded clinical events.</div>`;
      } else {
        eventsTable.innerHTML = `
          <table class="data-table text-xs">
            <thead>
              <tr>
                <th>Date</th>
                <th>Animal</th>
                <th>Observation</th>
                <th>Symptoms</th>
              </tr>
            </thead>
            <tbody>
              ${events.map(ev => `
                <tr>
                  <td class="font-mono text-secondary">${ev.record_date || 'N/A'}</td>
                  <td class="font-mono"><a href="#/timeline?id=${ev.animal_id}">${ev.animal_id}</a></td>
                  <td class="font-semibold text-danger">${escapeHtml(ev.diagnosis)}</td>
                  <td class="text-truncate max-w-xs text-secondary">${escapeHtml(ev.symptoms || '—')}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        `;
      }
    }
  },

  renderError(msg) {
    if (this.container) {
      this.container.innerHTML = `
        <div class="card p-6 text-center">
          <div class="text-danger text-lg mb-2">⚠ Command Center Error</div>
          <p class="text-sm text-secondary mb-4">${escapeHtml(msg)}</p>
          <button class="btn btn-primary btn-sm" onclick="window.location.reload()">Retry Connection</button>
        </div>
      `;
    }
  }
};

function escapeHtml(str) {
  if (!str) return "";
  return String(str).replace(/[&<>"']/g, s => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  }[s]));
}
