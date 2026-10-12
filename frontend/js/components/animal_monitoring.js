/**
 * Individual Animal Monitoring & Baseline Telemetry Page (Part B).
 * 
 * Provides:
 * - Real animal profile and record status
 * - Individual historical baseline (with strict temporal leakage prevention: t < T)
 * - Genuine deviations from individual baseline (REST, EAT, IN_ALLEYS, ACTIVITY_LEVEL)
 * - Non-diagnostic prospective ML health-risk signals (V1.0)
 * - Activity anomalies and veterinary alerts
 * - Longitudinal multi-modal timeline (DATA EVENT, MODEL PREDICTION, ANOMALY, ALERT, HEALTH RECORD)
 * - Honest data-quality audit flags
 */

import { api } from "../api.js";

export const AnimalMonitoring = {
  container: null,
  currentLivestockId: "1",
  currentRefDate: "",
  activeFilter: "ALL",

  async render(container, livestockId = null) {
    this.container = container;
    if (livestockId) {
      this.currentLivestockId = String(livestockId);
    }

    container.innerHTML = `
      <div class="page-header flex-between flex-wrap gap-3 mb-4">
        <div>
          <h1 class="page-title text-xl font-bold">Individual Animal Health Monitoring</h1>
          <p class="text-sm text-secondary">
            Longitudinal sensor telemetry, animal-specific baseline deviation, and prospective risk analysis.
          </p>
        </div>
        <div class="flex-row gap-2 items-center flex-wrap">
          <div class="search-input-wrap">
            <input type="text" id="mon-animal-id-input" class="form-input text-sm" placeholder="Database ID or Tag (e.g. 1)" value="${this.currentLivestockId}" style="width: 170px;" />
          </div>
          <div class="date-input-wrap">
            <input type="date" id="mon-ref-date-input" class="form-input text-sm" title="Evaluation Reference Date (T)" value="${this.currentRefDate}" style="width: 145px;" />
          </div>
          <button id="btn-load-monitoring" class="btn btn-primary btn-sm">Load Telemetry</button>
        </div>
      </div>

      <!-- Main Shell Grid -->
      <div id="monitoring-content-wrap">
        <div class="card p-6 text-center text-secondary loading-spinner">
          Connecting individual animal telemetry and historical baselines...
        </div>
      </div>
    `;

    this.bindGlobalEvents();
    await this.loadMonitoring(this.currentLivestockId, this.currentRefDate);
  },

  bindGlobalEvents() {
    const btn = document.getElementById("btn-load-monitoring");
    const idInput = document.getElementById("mon-animal-id-input");
    const dateInput = document.getElementById("mon-ref-date-input");

    if (btn) {
      btn.addEventListener("click", () => {
        const idVal = idInput.value.trim();
        const dateVal = dateInput.value;
        if (idVal) {
          this.currentLivestockId = idVal;
          this.currentRefDate = dateVal;
          this.loadMonitoring(idVal, dateVal);
        }
      });
    }

    if (idInput) {
      idInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter") btn?.click();
      });
    }
  },

  async loadMonitoring(livestockId, refDate = "") {
    const wrap = document.getElementById("monitoring-content-wrap");
    if (!wrap) return;

    wrap.innerHTML = `<div class="card p-6 text-center text-secondary loading-spinner">Retrieving animal records and computing prior baseline...</div>`;

    try {
      const params = {};
      if (refDate) params.reference_date = refDate;
      const res = await api.getAnimalMonitoring(livestockId, params);

      if (!res.ok) {
        this.renderError(res.error || `Animal record '${livestockId}' could not be accessed. Verify farm scope and permissions.`);
        return;
      }

      this.renderDashboard(res.data);
    } catch (err) {
      this.renderError(err.message || "Failed to load individual animal monitoring.");
    }
  },

  renderDashboard(data) {
    const wrap = document.getElementById("monitoring-content-wrap");
    if (!wrap) return;

    const { animal, baseline, activity, risk_predictions, anomalies, alerts, health_records, timeline, data_quality } = data;

    wrap.innerHTML = `
      <!-- 1. Animal Identity Header -->
      <div class="card p-4 mb-4">
        <div class="flex-between flex-wrap gap-4 items-center">
          <div class="flex-row gap-4 items-center">
            <div class="animal-avatar-box">
              ${animal.photo_url 
                ? `<img src="${animal.photo_url}" alt="Animal ${escapeHtml(animal.animal_id)}" class="animal-avatar-img" />`
                : `<div class="avatar-placeholder">${escapeHtml(animal.species ? animal.species.slice(0, 2).toUpperCase() : 'BO')}</div>`
              }
            </div>
            <div>
              <div class="flex-row items-center gap-2">
                <h2 class="text-xl font-bold font-mono">${escapeHtml(animal.animal_id)}</h2>
                <span class="badge ${animal.health_status === 'healthy' ? 'badge-success' : 'badge-danger'}">
                  ${escapeHtml(animal.health_status || 'Under Observation')}
                </span>
                <span class="badge badge-subtle text-xs">Farm #${animal.farm_id}</span>
              </div>
              <div class="text-xs text-secondary mt-1">
                <strong>Species:</strong> ${escapeHtml(animal.species)} |
                <strong>Breed:</strong> ${escapeHtml(animal.breed)} |
                <strong>Sex:</strong> ${escapeHtml(animal.sex)} |
                <strong>DOB:</strong> ${animal.date_of_birth || 'N/A'}
              </div>
            </div>
          </div>
          <div class="text-right text-xs text-secondary max-w-sm">
            <span class="badge badge-info mb-1">PROVENANCE NOTICE</span>
            <p class="text-2xs text-muted leading-tight">${escapeHtml(animal.photo_disclaimer)}</p>
          </div>
        </div>
      </div>

      <!-- 2. Data Quality & Audit Overview -->
      <div class="card p-3 mb-4 bg-surface-elevated">
        <div class="flex-between items-center mb-2">
          <strong class="text-xs uppercase font-semibold text-secondary">Data Completeness & Scientific Integrity Audit</strong>
          <span class="badge ${data_quality.has_sufficient_history ? 'badge-success' : 'badge-warning'}">
            ${data_quality.has_sufficient_history ? 'SUFFICIENT PRIOR HISTORY' : 'INSUFFICIENT HISTORY'}
          </span>
        </div>
        <div class="grid grid-cols-2 md:grid-cols-4 gap-2 text-xs">
          <div class="p-2 bg-subtle rounded">
            <span class="text-muted block text-2xs">Prior Sensor Days</span>
            <strong>${data_quality.history_days_count} days</strong> (min: ${baseline.required_history_days})
          </div>
          <div class="p-2 bg-subtle rounded">
            <span class="text-muted block text-2xs">Partial Telemetry Days</span>
            <strong>${data_quality.partial_days_count} days</strong>
          </div>
          <div class="p-2 bg-subtle rounded">
            <span class="text-muted block text-2xs">ML Predictions Stored</span>
            <strong>${data_quality.predictions_count} records</strong>
          </div>
          <div class="p-2 bg-subtle rounded">
            <span class="text-muted block text-2xs">Anomalies / Alerts</span>
            <strong>${data_quality.anomalies_count} / ${data_quality.alerts_count}</strong>
          </div>
        </div>
        ${data_quality.status_messages.length > 0 ? `
          <div class="mt-2 text-2xs text-muted flex-row gap-2 flex-wrap">
            ${data_quality.status_messages.map(m => `<span>• ${escapeHtml(m)}</span>`).join('')}
          </div>
        ` : ''}
      </div>

      <!-- 3. Individual Baseline & Deviations Grid -->
      <div class="card p-4 mb-4">
        <div class="flex-between items-center mb-3">
          <div>
            <h3 class="card-title text-base font-semibold">Individual Historical Baseline & Deviations</h3>
            <p class="text-xs text-secondary">${escapeHtml(baseline.message)}</p>
          </div>
          <span class="badge ${baseline.has_sufficient_history ? 'badge-primary' : 'badge-subtle'}">
            Ref Date: ${baseline.reference_date || 'N/A'}
          </span>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-4 gap-3">
          ${this.renderDeviationCard(baseline.deviations.REST, "Rest Duration", "REST")}
          ${this.renderDeviationCard(baseline.deviations.EAT, "Feeding Duration", "EAT")}
          ${this.renderDeviationCard(baseline.deviations.IN_ALLEYS, "Alley Time", "IN_ALLEYS")}
          ${this.renderDeviationCard(baseline.deviations.ACTIVITY_LEVEL, "Activity Index", "ACTIVITY_LEVEL")}
        </div>
      </div>

      <!-- 4. Activity Time-Series Chart (Interactive Pure SVG) -->
      ${this.renderActivityChart(activity, baseline)}

      <!-- 5. Prospective ML Risk & Anomaly Signals -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
        <!-- ML Health Risk Card -->
        <div class="card p-4">
          <div class="flex-between items-center mb-2">
            <h3 class="card-title text-sm font-semibold">Prospective ML Health-Risk Signal</h3>
            <span class="badge badge-info">V1.0 MODEL</span>
          </div>
          ${risk_predictions.length > 0 ? `
            <div class="p-3 bg-subtle rounded mb-3">
              <div class="flex-between mb-1">
                <span class="text-xs text-muted font-mono">Prediction Date: ${risk_predictions[0].prediction_date}</span>
                <span class="badge ${this.getRiskBadgeClass(risk_predictions[0].risk_level)}">
                  ${risk_predictions[0].risk_level.toUpperCase()} RISK
                </span>
              </div>
              <div class="flex-row items-baseline gap-2 mb-2">
                <span class="text-2xl font-bold font-mono">${(risk_predictions[0].risk_probability * 100).toFixed(1)}%</span>
                <span class="text-xs text-secondary">7-day event probability</span>
              </div>
              <div class="progress-bar mb-2">
                <div class="progress-fill ${this.getRiskBarClass(risk_predictions[0].risk_level)}" style="width: ${Math.min(100, risk_predictions[0].risk_probability * 100)}%;"></div>
              </div>
              <p class="text-xs text-secondary mb-1">${escapeHtml(risk_predictions[0].interpretation)}</p>
              <div class="text-2xs text-muted italic">${escapeHtml(risk_predictions[0].disclaimer)}</div>
            </div>
            <div class="text-2xs text-muted">
              Target: ${escapeHtml(risk_predictions[0].target_definition)}
            </div>
          ` : `
            <div class="empty-state p-4 text-center text-secondary text-xs">
              No prospective ML health-risk predictions have been logged for this animal.
            </div>
          `}
        </div>

        <!-- Activity Anomalies & Alerts Card -->
        <div class="card p-4">
          <div class="flex-between items-center mb-2">
            <h3 class="card-title text-sm font-semibold">Activity Anomalies & Veterinary Alerts</h3>
            <span class="badge badge-subtle">${anomalies.length + alerts.length} Signals</span>
          </div>
          <div class="signal-scroll-area" style="max-height: 240px; overflow-y: auto;">
            ${alerts.length > 0 || anomalies.length > 0 ? `
              <div class="flex-col gap-2">
                ${alerts.map(a => `
                  <div class="p-2 rounded bg-subtle flex-between items-center text-xs">
                    <div>
                      <div class="flex-row items-center gap-1">
                        <span class="badge ${a.severity === 'danger' ? 'badge-danger' : 'badge-warning'} text-2xs uppercase">${a.severity}</span>
                        <strong>${escapeHtml(a.title)}</strong>
                      </div>
                      <p class="text-2xs text-secondary mt-1">${escapeHtml(a.message)}</p>
                    </div>
                    <span class="text-2xs text-muted font-mono">${a.created_at.slice(0, 10)}</span>
                  </div>
                `).join('')}
                ${anomalies.map(an => `
                  <div class="p-2 rounded bg-subtle flex-between items-center text-xs">
                    <div>
                      <div class="flex-row items-center gap-1">
                        <span class="badge badge-info text-2xs uppercase">ANOMALY</span>
                        <strong>${escapeHtml(an.source)}</strong>
                      </div>
                      <p class="text-2xs text-secondary mt-1">${escapeHtml(an.explanation)}</p>
                    </div>
                    <span class="text-2xs text-muted font-mono">${an.reference_date}</span>
                  </div>
                `).join('')}
              </div>
            ` : `
              <div class="empty-state p-4 text-center text-secondary text-xs">
                No active activity anomalies or veterinary alerts logged for this animal.
              </div>
            `}
          </div>
        </div>
      </div>

      <!-- 6. Unified Chronological Timeline -->
      <div class="card p-4">
        <div class="flex-between items-center mb-3 flex-wrap gap-2">
          <div>
            <h3 class="card-title text-base font-semibold">Animal Longitudinal Timeline</h3>
            <p class="text-xs text-secondary">Chronological unified record stream sorted newest first.</p>
          </div>
          <div class="flex-row gap-1 flex-wrap" id="timeline-category-filters">
            ${["ALL", "HEALTH RECORD", "MODEL PREDICTION", "ANOMALY", "ALERT", "DATA EVENT"].map(cat => `
              <button class="btn btn-xs ${this.activeFilter === cat ? 'btn-primary' : 'btn-secondary'} btn-filter-cat" data-cat="${cat}">
                ${cat}
              </button>
            `).join('')}
          </div>
        </div>

        <div id="timeline-stream-nodes" class="timeline-nodes">
          ${this.renderTimelineNodes(timeline)}
        </div>
      </div>
    `;

    this.bindTimelineFilters(timeline);
  },

  renderDeviationCard(dev, label, code) {
    if (!dev || dev.status === "insufficient_history") {
      return `
        <div class="card p-3 bg-subtle">
          <span class="text-2xs text-muted block uppercase font-mono">${code}</span>
          <strong class="text-sm font-semibold">${label}</strong>
          <div class="mt-2 text-xs text-warning">
            ${dev ? escapeHtml(dev.message) : "Insufficient historical data for baseline."}
          </div>
        </div>
      `;
    }

    const isHigh = dev.standardized_deviation !== null && dev.standardized_deviation > 1.5;
    const isLow = dev.standardized_deviation !== null && dev.standardized_deviation < -1.5;
    const devBadgeClass = isHigh || isLow ? "badge-warning" : "badge-success";

    return `
      <div class="card p-3 bg-subtle">
        <div class="flex-between items-start mb-1">
          <div>
            <span class="text-2xs text-muted block uppercase font-mono">${code}</span>
            <strong class="text-sm font-semibold">${label}</strong>
          </div>
          ${dev.standardized_deviation !== null ? `
            <span class="badge ${devBadgeClass} text-2xs font-mono">
              ${dev.standardized_deviation > 0 ? '+' : ''}${dev.standardized_deviation.toFixed(2)} &sigma;
            </span>
          ` : ''}
        </div>

        <div class="mt-2">
          <div class="flex-between text-xs mb-1">
            <span class="text-secondary">Current (${dev.unit}):</span>
            <strong class="font-mono text-sm">${dev.current_value !== null ? dev.current_value : 'N/A'}</strong>
          </div>
          <div class="flex-between text-xs text-muted mb-1">
            <span>Historical Mean:</span>
            <span class="font-mono">${dev.historical_mean !== null ? dev.historical_mean : 'N/A'}</span>
          </div>
          <div class="flex-between text-xs text-muted mb-2">
            <span>Prior Variability (&sigma;):</span>
            <span class="font-mono">&plusmn;${dev.historical_std !== null ? dev.historical_std : 'N/A'}</span>
          </div>
          <div class="p-1 bg-surface rounded text-2xs text-secondary flex-between">
            <span>${escapeHtml(dev.label)}:</span>
            <strong class="font-mono ${dev.deviation < 0 ? 'text-danger' : 'text-success'}">
              ${dev.deviation !== null ? (dev.deviation > 0 ? `+${dev.deviation}` : dev.deviation) : 'N/A'}
            </strong>
          </div>
        </div>
      </div>
    `;
  },

  renderActivityChart(activity, baseline) {
    if (!activity || activity.length === 0) {
      return `
        <div class="card p-4 mb-4 text-center text-xs text-secondary">
          No longitudinal sensor activity observations available to chart for this animal.
        </div>
      `;
    }

    const recent = activity.slice(-21); // Last 21 days
    const width = 800;
    const height = 180;
    const padX = 40;
    const padY = 25;

    // Chart REST duration (minutes)
    const restVals = recent.map(p => p.rest || 0);
    const maxVal = Math.max(1200, ...restVals);
    const minVal = 0;

    const scaleX = (idx) => padX + (idx / Math.max(1, recent.length - 1)) * (width - 2 * padX);
    const scaleY = (val) => height - padY - ((val - minVal) / (maxVal - minVal)) * (height - 2 * padY);

    const points = recent.map((p, i) => `${scaleX(i)},${scaleY(p.rest || 0)}`).join(" ");

    // Baseline Mean and Band if available
    let baselineLine = "";
    let baselineBand = "";
    const devRest = baseline.deviations?.REST;
    if (devRest && devRest.historical_mean) {
      const meanY = scaleY(devRest.historical_mean);
      const upperY = scaleY(devRest.historical_mean + (devRest.historical_std || 0));
      const lowerY = scaleY(Math.max(0, devRest.historical_mean - (devRest.historical_std || 0)));

      baselineLine = `<line x1="${padX}" y1="${meanY}" x2="${width - padX}" y2="${meanY}" stroke="var(--primary)" stroke-dasharray="4,4" stroke-width="1.5" />`;
      baselineBand = `<rect x="${padX}" y="${upperY}" width="${width - 2 * padX}" height="${Math.max(2, lowerY - upperY)}" fill="var(--primary)" opacity="0.08" />`;
    }

    return `
      <div class="card p-4 mb-4">
        <div class="flex-between items-center mb-2">
          <div>
            <h3 class="card-title text-sm font-semibold">Sensor Activity Trend & Individual Baseline Overlay</h3>
            <p class="text-2xs text-secondary">Daily REST time (min) over last ${recent.length} recorded days with historical mean overlay.</p>
          </div>
          <div class="flex-row gap-3 text-2xs">
            <span class="flex-row items-center gap-1"><span style="display:inline-block;width:10px;height:2px;background:#38bdf8;"></span> Observed REST</span>
            <span class="flex-row items-center gap-1"><span style="display:inline-block;width:10px;height:2px;background:var(--primary);border-top:1px dashed var(--primary);"></span> Individual Baseline Mean</span>
          </div>
        </div>

        <div style="width: 100%; overflow-x: auto;">
          <svg viewBox="0 0 ${width} ${height}" style="width: 100%; min-width: 600px; height: ${height}px;" class="telemetry-svg-chart">
            <!-- Grid Lines -->
            <line x1="${padX}" y1="${padY}" x2="${width - padX}" y2="${padY}" stroke="var(--border)" stroke-width="0.5" />
            <line x1="${padX}" y1="${height / 2}" x2="${width - padX}" y2="${height / 2}" stroke="var(--border)" stroke-width="0.5" />
            <line x1="${padX}" y1="${height - padY}" x2="${width - padX}" y2="${height - padY}" stroke="var(--border)" stroke-width="1" />

            <!-- Y Axis Labels -->
            <text x="${padX - 8}" y="${padY + 4}" font-size="9" fill="var(--text-muted)" text-anchor="end">${maxVal}m</text>
            <text x="${padX - 8}" y="${height / 2 + 4}" font-size="9" fill="var(--text-muted)" text-anchor="end">${Math.round(maxVal / 2)}m</text>
            <text x="${padX - 8}" y="${height - padY + 4}" font-size="9" fill="var(--text-muted)" text-anchor="end">0m</text>

            <!-- Baseline Band & Line -->
            ${baselineBand}
            ${baselineLine}

            <!-- Observed Line & Area -->
            <polyline fill="none" stroke="#38bdf8" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" points="${points}" />

            <!-- Points -->
            ${recent.map((p, i) => `
              <circle cx="${scaleX(i)}" cy="${scaleY(p.rest || 0)}" r="3" fill="#38bdf8">
                <title>${p.date}: ${p.rest} min REST</title>
              </circle>
            `).join('')}

            <!-- X Dates -->
            ${recent.filter((_, i) => i % 4 === 0 || i === recent.length - 1).map((p, i, arr) => {
              const origIdx = recent.indexOf(p);
              return `<text x="${scaleX(origIdx)}" y="${height - 6}" font-size="8.5" fill="var(--text-muted)" text-anchor="middle">${p.date.slice(5)}</text>`;
            }).join('')}
          </svg>
        </div>
      </div>
    `;
  },

  renderTimelineNodes(timeline) {
    if (!timeline || timeline.length === 0) {
      return `<div class="empty-state p-6 text-center text-secondary">No recorded events found in database for this animal.</div>`;
    }

    const filtered = this.activeFilter === "ALL" 
      ? timeline 
      : timeline.filter(ev => ev.event_category === this.activeFilter);

    if (filtered.length === 0) {
      return `<div class="empty-state p-4 text-center text-secondary">No events matching category '${this.activeFilter}'.</div>`;
    }

    const catBadgeClasses = {
      "HEALTH RECORD": "badge-info",
      "MODEL PREDICTION": "badge-primary",
      "ANOMALY": "badge-warning",
      "ALERT": "badge-danger",
      "DATA EVENT": "badge-subtle"
    };

    return filtered.map(ev => `
      <div class="timeline-item timeline-cat-${ev.event_category.replace(' ', '-').toLowerCase()}">
        <div class="timeline-content card p-3 mb-2">
          <div class="flex-between mb-1">
            <div class="flex-row items-center gap-2">
              <span class="badge ${catBadgeClasses[ev.event_category] || 'badge-subtle'} text-2xs uppercase font-mono">
                ${ev.event_category}
              </span>
              <strong class="text-xs font-semibold">${escapeHtml(ev.title)}</strong>
            </div>
            <span class="text-2xs text-secondary font-mono">${ev.date || 'Undated'}</span>
          </div>
          <p class="text-xs text-secondary mb-1">${escapeHtml(ev.details)}</p>
          <div class="text-2xs text-muted flex-between">
            <span>Source: ${escapeHtml(ev.source)}</span>
            ${ev.disclaimer ? `<span class="italic text-muted">${escapeHtml(ev.disclaimer)}</span>` : ''}
          </div>
        </div>
      </div>
    `).join('');
  },

  bindTimelineFilters(timeline) {
    document.querySelectorAll(".btn-filter-cat").forEach(btn => {
      btn.addEventListener("click", () => {
        this.activeFilter = btn.getAttribute("data-cat");
        document.querySelectorAll(".btn-filter-cat").forEach(b => {
          b.classList.remove("btn-primary");
          b.classList.add("btn-secondary");
        });
        btn.classList.remove("btn-secondary");
        btn.classList.add("btn-primary");

        const nodesEl = document.getElementById("timeline-stream-nodes");
        if (nodesEl) {
          nodesEl.innerHTML = this.renderTimelineNodes(timeline);
        }
      });
    });
  },

  getRiskBadgeClass(level) {
    switch ((level || "").toLowerCase()) {
      case "high":
      case "critical": return "badge-danger";
      case "moderate":
      case "medium": return "badge-warning";
      default: return "badge-success";
    }
  },

  getRiskBarClass(level) {
    switch ((level || "").toLowerCase()) {
      case "high":
      case "critical": return "progress-danger";
      case "moderate":
      case "medium": return "progress-warning";
      default: return "progress-success";
    }
  },

  renderError(msg) {
    const wrap = document.getElementById("monitoring-content-wrap");
    if (wrap) {
      wrap.innerHTML = `
        <div class="card p-6 text-center text-danger">
          <div class="text-base font-bold mb-2">⚠ Telemetry Record Unavailable</div>
          <p class="text-xs text-secondary mb-3">${escapeHtml(msg)}</p>
          <p class="text-2xs text-muted">Try database ID 1 or search within your assigned farm.</p>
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
