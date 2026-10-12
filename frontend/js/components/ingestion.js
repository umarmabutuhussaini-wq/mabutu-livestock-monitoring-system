/**
 * Activity Ingestion Component:
 * Ingest raw hourly activity observations with strict provenance preservation,
 * client-side pre-validation (1..24 hours, non-negative durations), and clear batch receipts.
 */
import { api } from "../api.js";
import { CONFIG } from "../config.js";

export function renderIngestion(container) {
  const today = new Date().toISOString().split("T")[0];

  container.innerHTML = `
    <div class="page-header">
      <div class="eyebrow"><span class="eyebrow-line"></span> TELEMETRY INGESTION</div>
      <h1 class="page-title">Activity Data Ingestion</h1>
      <p class="page-lede">Ingest authenticated hourly sensor observations with scientific provenance and strict 1–24 hour conventions.</p>
    </div>

    <div class="split-view">
      <!-- Input Panel -->
      <div class="panel">
        <div class="panel-header">
          <h3>Ingest Hourly Observations</h3>
          <button class="btn-secondary btn-sm" id="btn-load-sample">Load Valid Sample Day</button>
        </div>
        <div class="panel-body">
          <form id="ingest-form" class="app-form">
            <div class="form-row">
              <div class="form-group">
                <label>Source System</label>
                <input type="text" id="ingest-source-system" value="${CONFIG.SOURCE_SYSTEM_DEFAULT}" required />
              </div>
              <div class="form-group">
                <label>Dataset Version</label>
                <input type="text" id="ingest-dataset-ver" value="${CONFIG.SOURCE_DATASET_VERSION}" required />
              </div>
              <div class="form-group">
                <label>Batch Reference</label>
                <input type="text" id="ingest-batch-ref" value="BATCH-${Date.now().toString().slice(-6)}" required />
              </div>
            </div>

            <div class="form-divider">Observation Entry</div>

            <div class="form-row">
              <div class="form-group">
                <label>Source Cow ID</label>
                <input type="text" id="ingest-cow-id" placeholder="e.g. COW_001" value="COW_001" required />
              </div>
              <div class="form-group">
                <label>Observation Date</label>
                <input type="date" id="ingest-date" value="${today}" required />
              </div>
              <div class="form-group">
                <label>Hour (Strictly 1–24)</label>
                <select id="ingest-hour" required>
                  ${Array.from({ length: 24 }, (_, i) => `<option value="${i + 1}">Hour ${i + 1}</option>`).join("")}
                </select>
                <small class="field-hint">INRAE convention uses 1–24, NOT 0–23</small>
              </div>
            </div>

            <div class="form-row">
              <div class="form-group">
                <label>In Alleys (sec/hr)</label>
                <input type="number" id="ingest-alleys" min="0" max="3600" step="0.1" value="450.0" required />
              </div>
              <div class="form-group">
                <label>Rest (sec/hr)</label>
                <input type="number" id="ingest-rest" min="0" max="3600" step="0.1" value="2200.0" required />
              </div>
              <div class="form-group">
                <label>Eat (sec/hr)</label>
                <input type="number" id="ingest-eat" min="0" max="3600" step="0.1" value="850.0" required />
              </div>
              <div class="form-group">
                <label>Activity Level (sensor delta)</label>
                <input type="number" id="ingest-activity" step="0.1" value="-85.5" required />
                <small class="field-hint">Negative sensor deltas are valid</small>
              </div>
            </div>

            <div class="form-actions">
              <button type="submit" class="btn-primary" id="btn-submit-ingest">Submit Observation Batch</button>
              <button type="button" class="btn-outline" id="btn-toggle-json">Paste JSON Batch</button>
            </div>

            <!-- Optional JSON Batch Payload Area -->
            <div id="json-batch-wrapper" class="hidden mt-3">
              <label>Raw JSON Observations Payload</label>
              <textarea id="json-batch-input" rows="6" class="code-editor" placeholder='[{"source_cow_id": "COW_001", "observation_date": "2026-09-01", "observation_hour": 1, "in_alleys": 450, "rest": 2200, "eat": 850, "activity_level": -85.5}]'></textarea>
              <button type="button" class="btn-secondary btn-sm mt-2" id="btn-submit-json">Submit JSON Batch</button>
            </div>
          </form>
        </div>
      </div>

      <!-- Result / Receipt Panel -->
      <div class="panel">
        <div class="panel-header">
          <h3>Ingestion Receipt & Audit Feedback</h3>
        </div>
        <div class="panel-body" id="ingest-receipt-body">
          <div class="empty-state">Submit an observation or load a sample day to view ingestion feedback.</div>
        </div>
      </div>
    </div>

    <!-- Observation Explorer -->
    <div class="section-block mt-4">
      <div class="panel">
        <div class="panel-header">
          <h3>Stored Activity Observations Explorer</h3>
          <div class="filter-group">
            <input type="text" id="filter-cow-id" placeholder="Filter by Cow ID..." value="COW_001" style="width: 160px;" />
            <button class="btn-sm" id="btn-refresh-obs">Refresh Observations</button>
          </div>
        </div>
        <div class="panel-body" id="obs-table-container">
          <div class="loading-spinner">Querying observations...</div>
        </div>
      </div>
    </div>
  `;

  // Attach Event Handlers
  const form = document.getElementById("ingest-form");
  const btnSample = document.getElementById("btn-load-sample");
  const btnToggleJson = document.getElementById("btn-toggle-json");
  const jsonWrapper = document.getElementById("json-batch-wrapper");
  const btnSubmitJson = document.getElementById("btn-submit-json");
  const btnRefreshObs = document.getElementById("btn-refresh-obs");

  btnToggleJson.addEventListener("click", () => {
    jsonWrapper.classList.toggle("hidden");
  });

  btnSample.addEventListener("click", () => {
    loadFullDaySample();
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    await submitSingleObservation();
  });

  btnSubmitJson.addEventListener("click", async () => {
    await submitJsonBatch();
  });

  btnRefreshObs.addEventListener("click", () => {
    refreshObservationsTable();
  });

  // Initial load of observations
  refreshObservationsTable();
}

async function submitSingleObservation() {
  const receiptBody = document.getElementById("ingest-receipt-body");
  receiptBody.innerHTML = `<div class="loading-spinner">Ingesting observation...</div>`;

  const obs = {
    source_cow_id: document.getElementById("ingest-cow-id").value.trim(),
    observation_date: document.getElementById("ingest-date").value,
    observation_hour: parseInt(document.getElementById("ingest-hour").value, 10),
    in_alleys: parseFloat(document.getElementById("ingest-alleys").value),
    rest: parseFloat(document.getElementById("ingest-rest").value),
    eat: parseFloat(document.getElementById("ingest-eat").value),
    activity_level: parseFloat(document.getElementById("ingest-activity").value),
    livestock_id: null,
  };

  const payload = {
    source_system: document.getElementById("ingest-source-system").value.trim(),
    source_dataset_version: document.getElementById("ingest-dataset-ver").value.trim(),
    source_doi: CONFIG.SOURCE_DOI,
    source_file_reference: document.getElementById("ingest-batch-ref").value.trim() || "web_ui_ingestion",
    source_file_hash: null,
    ingestion_schema_version: "v1.0",
    observations: [obs],
  };

  const res = await api.ingestActivity(payload);
  renderReceipt(res, receiptBody);
  refreshObservationsTable();
}

async function submitJsonBatch() {
  const receiptBody = document.getElementById("ingest-receipt-body");
  const rawJson = document.getElementById("json-batch-input").value.trim();
  if (!rawJson) {
    alert("Please enter a JSON array of observations");
    return;
  }

  let observations = [];
  try {
    observations = JSON.parse(rawJson);
    if (!Array.isArray(observations)) {
      alert("JSON payload must be an array of observation objects");
      return;
    }
  } catch (err) {
    alert("Invalid JSON format: " + err.message);
    return;
  }

  receiptBody.innerHTML = `<div class="loading-spinner">Ingesting batch of ${observations.length} observations...</div>`;

  const payload = {
    source_system: document.getElementById("ingest-source-system").value.trim(),
    source_dataset_version: document.getElementById("ingest-dataset-ver").value.trim(),
    source_doi: CONFIG.SOURCE_DOI,
    source_file_reference: document.getElementById("ingest-batch-ref").value.trim() || "web_ui_batch",
    source_file_hash: null,
    ingestion_schema_version: "v1.0",
    observations,
  };

  const res = await api.ingestActivity(payload);
  renderReceipt(res, receiptBody);
  refreshObservationsTable();
}

function loadFullDaySample() {
  const cowId = document.getElementById("ingest-cow-id").value.trim() || "COW_001";
  const dateStr = document.getElementById("ingest-date").value;
  const sampleRows = [];

  for (let h = 1; h <= 24; h++) {
    // Generate realistic diurnal variations
    const isDay = h >= 6 && h <= 18;
    sampleRows.push({
      source_cow_id: cowId,
      observation_date: dateStr,
      observation_hour: h,
      in_alleys: isDay ? 600.0 + (h * 15) : 250.0,
      rest: isDay ? 1800.0 : 2800.0 - (h * 20),
      eat: isDay ? 1100.0 : 400.0,
      activity_level: isDay ? -50.0 + (h * 5) : -180.0,
      livestock_id: null,
    });
  }

  document.getElementById("json-batch-input").value = JSON.stringify(sampleRows, null, 2);
  document.getElementById("json-batch-wrapper").classList.remove("hidden");
  window.showToast("Loaded 24-hour sample batch into JSON panel. Click 'Submit JSON Batch' to ingest.", "info");
}

function renderReceipt(res, container) {
  if (!res.ok) {
    container.innerHTML = `
      <div class="alert-box error">
        <strong>Ingestion Failed</strong>
        <p>${res.error || "An error occurred during ingestion."}</p>
        <div class="text-muted font-mono mt-2">HTTP Status: ${res.status}</div>
      </div>
    `;
    return;
  }

  const b = res.data;
  container.innerHTML = `
    <div class="receipt-card">
      <div class="receipt-header">
        <span class="badge ${b.status === 'completed' ? 'mint' : 'amber'}">${b.status.toUpperCase()}</span>
        <span class="font-mono text-muted">Batch #${b.batch_id}</span>
      </div>

      <div class="receipt-grid">
        <div class="receipt-stat">
          <label>Total Received</label>
          <div class="value">${b.total_received}</div>
        </div>
        <div class="receipt-stat">
          <label>Accepted Rows</label>
          <div class="value text-mint">${b.accepted_count}</div>
        </div>
        <div class="receipt-stat">
          <label>Duplicates (Idempotent)</label>
          <div class="value text-blue">${b.duplicate_count}</div>
        </div>
        <div class="receipt-stat">
          <label>Rejected / Conflicts</label>
          <div class="value text-rose">${b.rejected_count}</div>
        </div>
      </div>

      ${b.errors && b.errors.length > 0 ? `
        <div class="error-log">
          <strong>Validation Errors:</strong>
          <ul>
            ${b.errors.map(err => `
              <li>Row ${err.index !== undefined ? err.index : 'N/A'}: ${err.reason} (${err.source_cow_id} @ ${err.date} H${err.hour})</li>
            `).join('')}
          </ul>
        </div>
      ` : `
        <div class="success-banner mt-3">
          ✓ All valid observation rows were accepted and persisted. Provenance preserved.
        </div>
      `}
    </div>
  `;
}

async function refreshObservationsTable() {
  const container = document.getElementById("obs-table-container");
  if (!container) return;

  const cowId = document.getElementById("filter-cow-id")?.value.trim() || undefined;
  container.innerHTML = `<div class="loading-spinner">Querying observations...</div>`;

  const res = await api.listObservations({ source_cow_id: cowId, limit: 25 });
  if (!res.ok) {
    container.innerHTML = `<div class="empty-state text-rose">${res.error || "Failed to load observations"}</div>`;
    return;
  }

  const items = res.data;
  if (!items || items.length === 0) {
    container.innerHTML = `<div class="empty-state">No observations found${cowId ? ' for ' + cowId : ''}.</div>`;
    return;
  }

  container.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>ID</th>
          <th>Cow ID</th>
          <th>Date</th>
          <th>Hour (1-24)</th>
          <th>IN_ALLEYS</th>
          <th>REST</th>
          <th>EAT</th>
          <th>ACTIVITY_LEVEL</th>
          <th>Status</th>
        </tr>
      </thead>
      <tbody>
        ${items.map(row => `
          <tr>
            <td class="font-mono text-muted">${row.id}</td>
            <td><strong>${row.source_cow_id}</strong></td>
            <td class="font-mono">${row.observation_date}</td>
            <td class="font-mono text-center">${row.observation_hour}</td>
            <td>${Number(row.in_alleys).toFixed(1)}s</td>
            <td>${Number(row.rest).toFixed(1)}s</td>
            <td>${Number(row.eat).toFixed(1)}s</td>
            <td>${Number(row.activity_level).toFixed(2)}</td>
            <td><span class="badge ${row.quality_status === 'valid' ? 'mint' : 'amber'}">${row.quality_status}</span></td>
          </tr>
        `).join('')}
      </tbody>
    </table>
  `;
}
