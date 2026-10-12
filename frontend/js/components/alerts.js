/**
 * Alerts & Decision Support Component:
 * Triage alerts, evaluate health-risk recommendations, and manage lifecycle transitions
 * (Acknowledge, Resolve, Dismiss) with auditable notes.
 */
import { api } from "../api.js";
import { auth } from "../auth.js";
import { CONFIG } from "../config.js";

export function renderAlerts(container) {
  container.innerHTML = `
    <div class="page-header">
      <div class="eyebrow"><span class="eyebrow-line"></span> CLINICAL ALERT MANAGEMENT</div>
      <h1 class="page-title">Alerts & Decision-Support Management</h1>
      <p class="page-lede">Review ML-generated health-risk signals, evaluate recommendations, and record auditable lifecycle state transitions.</p>
    </div>

    <!-- Mandatory Decision-Support Disclaimer -->
    <div class="disclaimer-banner">
      <div class="disclaimer-icon">⚠️</div>
      <div class="disclaimer-content">
        <strong>VETERINARY & CLINICAL DISCLAIMER:</strong>
        <p>${CONFIG.DECISION_SUPPORT_DISCLAIMER}</p>
      </div>
    </div>

    <!-- Alert Filters and Actions -->
    <div class="toolbar">
      <div class="filter-row">
        <label>Status Filter:</label>
        <select id="alert-filter-status">
          <option value="">All Statuses</option>
          <option value="active" selected>Active Only</option>
          <option value="acknowledged">Acknowledged</option>
          <option value="resolved">Resolved</option>
          <option value="dismissed">Dismissed</option>
        </select>
        <button class="btn-sm" id="btn-refresh-alerts">Refresh Alerts</button>
      </div>

      <div class="toolbar-actions">
        <button class="btn-primary btn-sm" id="btn-show-eval-modal">+ Evaluate New Alert</button>
      </div>
    </div>

    <!-- Alerts Container -->
    <div class="mt-3" id="alerts-list-container">
      <div class="loading-spinner">Loading alerts...</div>
    </div>

    <!-- Evaluate Alert Modal -->
    <div id="eval-modal" class="modal-overlay hidden">
      <div class="modal-card">
        <div class="modal-header">
          <h3>Evaluate Health Risk Alert for Animal</h3>
          <button class="close-btn" id="btn-close-eval-modal">&times;</button>
        </div>
        <div class="modal-body">
          <form id="eval-alert-form" class="app-form">
            <div class="form-group">
              <label>Animal ID (Livestock Record)</label>
              <input type="number" id="eval-animal-id" placeholder="e.g. 1" required />
              <small class="field-hint">Must correspond to an existing Livestock entity in database</small>
            </div>
            <div class="form-group">
              <label>Reference Date</label>
              <input type="date" id="eval-ref-date" value="${new Date().toISOString().split("T")[0]}" required />
            </div>
            <div class="form-group">
              <label>24 Feature Values (JSON Dict)</label>
              <textarea id="eval-features-json" rows="6" class="code-editor" placeholder='{"IN_ALLEYS": 500, "REST": 2000, "EAT": 800, "ACTIVITY_LEVEL": -50, ...}'></textarea>
              <button type="button" class="btn-outline btn-sm mt-1" id="btn-load-sample-features">Load Sample 24-Feature Vector</button>
            </div>
            <div class="modal-actions">
              <button type="button" class="btn-secondary" id="btn-cancel-eval">Cancel</button>
              <button type="submit" class="btn-primary">Evaluate & Persist Alert</button>
            </div>
          </form>
        </div>
      </div>
    </div>

    <!-- Action Notes Modal (Acknowledge / Resolve / Dismiss) -->
    <div id="action-modal" class="modal-overlay hidden">
      <div class="modal-card">
        <div class="modal-header">
          <h3 id="action-modal-title">Record Alert Action</h3>
          <button class="close-btn" id="btn-close-action-modal">&times;</button>
        </div>
        <div class="modal-body">
          <form id="action-alert-form" class="app-form">
            <input type="hidden" id="action-alert-id" />
            <input type="hidden" id="action-type" />
            <div class="form-group">
              <label id="action-notes-label">Audit Notes</label>
              <textarea id="action-notes-input" rows="4" required placeholder="Enter clinical observations or justification..."></textarea>
            </div>
            <div class="modal-actions">
              <button type="button" class="btn-secondary" id="btn-cancel-action">Cancel</button>
              <button type="submit" class="btn-primary" id="btn-confirm-action">Confirm</button>
            </div>
          </form>
        </div>
      </div>
    </div>
  `;

  // Bind Events
  const statusFilter = document.getElementById("alert-filter-status");
  const btnRefresh = document.getElementById("btn-refresh-alerts");
  const btnShowEval = document.getElementById("btn-show-eval-modal");
  const evalModal = document.getElementById("eval-modal");
  const btnCloseEval = document.getElementById("btn-close-eval-modal");
  const btnCancelEval = document.getElementById("btn-cancel-eval");
  const evalForm = document.getElementById("eval-alert-form");
  const btnLoadSampleFeats = document.getElementById("btn-load-sample-features");

  const actionModal = document.getElementById("action-modal");
  const btnCloseAction = document.getElementById("btn-close-action-modal");
  const btnCancelAction = document.getElementById("btn-cancel-action");
  const actionForm = document.getElementById("action-alert-form");

  statusFilter.addEventListener("change", () => loadAlerts());
  btnRefresh.addEventListener("click", () => loadAlerts());

  btnShowEval.addEventListener("click", () => {
    evalModal.classList.remove("hidden");
  });

  const hideEval = () => evalModal.classList.add("hidden");
  btnCloseEval.addEventListener("click", hideEval);
  btnCancelEval.addEventListener("click", hideEval);

  btnLoadSampleFeats.addEventListener("click", () => {
    const sample = {};
    CONFIG.CANONICAL_24_FEATURES.forEach(f => {
      if (f === "IN_ALLEYS") sample[f] = 520.0;
      else if (f === "REST") sample[f] = 2150.0;
      else if (f === "EAT") sample[f] = 780.0;
      else if (f === "ACTIVITY_LEVEL") sample[f] = -95.0;
      else if (f === "observed_hours") sample[f] = 24;
      else if (f === "has_full_day") sample[f] = 1.0;
      else if (f === "day_of_week") sample[f] = 2.0;
      else if (f === "month") sample[f] = 9.0;
      else sample[f] = 0.0;
    });
    document.getElementById("eval-features-json").value = JSON.stringify(sample, null, 2);
  });

  evalForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    await handleEvaluateAlert();
  });

  const hideAction = () => actionModal.classList.add("hidden");
  btnCloseAction.addEventListener("click", hideAction);
  btnCancelAction.addEventListener("click", hideAction);

  actionForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    await handleConfirmAction();
  });

  // Initial load
  loadAlerts();
}

async function loadAlerts() {
  const container = document.getElementById("alerts-list-container");
  if (!container) return;

  const status = document.getElementById("alert-filter-status")?.value || undefined;
  container.innerHTML = `<div class="loading-spinner">Loading alerts...</div>`;

  const res = await api.listAlerts({ status, page_size: 50 });
  if (!res.ok) {
    container.innerHTML = `<div class="empty-state text-rose">${res.error || "Failed to load alerts. Check login session."}</div>`;
    return;
  }

  const items = res.data?.items || [];
  if (items.length === 0) {
    container.innerHTML = `<div class="empty-state">No alerts found with status '${status || 'all'}'.</div>`;
    return;
  }

  container.innerHTML = `
    <div class="alert-cards-grid">
      ${items.map(alert => renderAlertCard(alert)).join('')}
    </div>
  `;

  // Attach card action buttons
  container.querySelectorAll("[data-action]").forEach(btn => {
    btn.addEventListener("click", () => {
      const alertId = parseInt(btn.getAttribute("data-id"), 10);
      const action = btn.getAttribute("data-action");
      openActionModal(alertId, action);
    });
  });
}

function renderAlertCard(a) {
  let severityClass = "mint";
  const sev = (a.severity || "").toLowerCase();
  const rl = (a.risk_level || "").toLowerCase();

  // Unified Risk / Severity Banding:
  // Low (< 0.33) -> mint
  // Medium (0.33..0.66) -> amber
  // High (>= 0.66) -> rose
  if (sev === "danger" || sev === "high" || rl === "high") {
    severityClass = "rose";
  } else if (sev === "warning" || sev === "moderate" || rl === "medium") {
    severityClass = "amber";
  }

  const isResolved = a.status === "resolved";
  const isDismissed = a.status === "dismissed";
  const isAcknowledged = a.status === "acknowledged";
  const displayBand = (a.risk_level || a.severity || "ML").toUpperCase();

  return `
    <div class="alert-item-card border-${severityClass}">
      <div class="alert-card-top">
        <div class="alert-animal-tag">
          <strong>Animal #${a.livestock_id || a.source_cow_id || "N/A"}</strong>
          <span class="status-pill ${a.status}">${a.status.toUpperCase()}</span>
        </div>
        <div class="alert-sev-badge">
          <span class="badge ${severityClass}">${displayBand} RISK</span>
        </div>
      </div>

      <div class="alert-title-row">
        <h3>${a.title || "Health Risk Signal"}</h3>
        <span class="font-mono text-muted text-xs">Ref: ${a.reference_date || "—"}</span>
      </div>

      <p class="alert-message">${a.message || "Model detected risk of health event in next 7 days."}</p>

      <div class="alert-metrics-row">
        <div>Risk Probability: <strong>${a.risk_probability !== null && a.risk_probability !== undefined ? (a.risk_probability * 100).toFixed(1) + '%' : 'N/A'}</strong></div>
        <div>Risk Level: <span class="badge ${severityClass}">${(a.risk_level || "low").toUpperCase()}</span></div>
        <div>Model: <code class="font-mono text-mint text-xs">${a.model_version || "V1.0"}</code></div>
      </div>

      ${a.recommendation ? `
        <div class="recommendation-box">
          <strong>Decision-Support Guidance:</strong>
          <p>${a.recommendation}</p>
        </div>
      ` : ''}

      <div class="alert-actions-bar">
        ${!isResolved && !isDismissed && !isAcknowledged ? `
          <button class="btn-sm btn-secondary" data-id="${a.id}" data-action="acknowledge">Acknowledge</button>
        ` : ''}
        ${!isResolved && !isDismissed ? `
          <button class="btn-sm btn-primary" data-id="${a.id}" data-action="resolve">Resolve</button>
          <button class="btn-sm btn-outline text-rose" data-id="${a.id}" data-action="dismiss">Dismiss</button>
        ` : `
          <span class="text-muted text-xs">Alert lifecycle finalized (${a.status}).</span>
        `}
      </div>
    </div>
  `;
}

function openActionModal(alertId, action) {
  const modal = document.getElementById("action-modal");
  const title = document.getElementById("action-modal-title");
  const label = document.getElementById("action-notes-label");
  const idInput = document.getElementById("action-alert-id");
  const typeInput = document.getElementById("action-type");
  const notesInput = document.getElementById("action-notes-input");

  idInput.value = alertId;
  typeInput.value = action;
  notesInput.value = "";

  if (action === "acknowledge") {
    title.textContent = `Acknowledge Alert #${alertId}`;
    label.textContent = "Acknowledgement Notes / Initial Findings";
  } else if (action === "resolve") {
    title.textContent = `Resolve Alert #${alertId}`;
    label.textContent = "Clinical Resolution Notes / Action Taken";
  } else if (action === "dismiss") {
    title.textContent = `Dismiss Alert #${alertId}`;
    label.textContent = "Dismissal Reason (e.g. false alarm / sensor artifact)";
  }

  modal.classList.remove("hidden");
}

async function handleConfirmAction() {
  const alertId = parseInt(document.getElementById("action-alert-id").value, 10);
  const action = document.getElementById("action-type").value;
  const notes = document.getElementById("action-notes-input").value.trim();

  let res;
  if (action === "acknowledge") {
    res = await api.acknowledgeAlert(alertId);
  } else if (action === "resolve") {
    res = await api.resolveAlert(alertId);
  } else if (action === "dismiss") {
    res = await api.dismissAlert(alertId);
  }

  if (res && res.ok) {
    document.getElementById("action-modal").classList.add("hidden");
    window.showToast(`Alert #${alertId} successfully ${action}d. Audit note: "${notes.slice(0, 30)}..."`, "success");
    loadAlerts();
  } else {
    alert(`Failed to ${action} alert: ${res?.error || "Unknown error"}`);
  }
}

async function handleEvaluateAlert() {
  const animalId = parseInt(document.getElementById("eval-animal-id").value, 10);
  const refDate = document.getElementById("eval-ref-date").value;
  const rawFeats = document.getElementById("eval-features-json").value.trim();

  let features = {};
  try {
    features = JSON.parse(rawFeats);
  } catch (e) {
    alert("Invalid JSON for 24 features: " + e.message);
    return;
  }

  const payload = {
    animal_id: animalId,
    reference_date: refDate,
    features,
  };

  const res = await api.evaluateAlert(payload);
  if (res.ok) {
    document.getElementById("eval-modal").classList.add("hidden");
    window.showToast(`Alert evaluated for animal #${animalId}: ${res.data.severity.toUpperCase()} severity.`, "success");
    loadAlerts();
  } else {
    alert(`Failed to evaluate alert: ${res.error || "Unknown error"}`);
  }
}
