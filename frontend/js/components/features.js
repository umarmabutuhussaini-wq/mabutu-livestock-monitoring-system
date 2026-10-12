/**
 * Cow-Day Feature Assembly Component:
 * Computes cow-day aggregates, applies row-based shift(1).rolling(7, min_periods=3),
 * enforces zero leakage, and displays the exact canonical 24-feature contract.
 */
import { api } from "../api.js";
import { CONFIG } from "../config.js";

export function renderFeatures(container) {
  const today = new Date().toISOString().split("T")[0];

  container.innerHTML = `
    <div class="page-header">
      <div class="eyebrow"><span class="eyebrow-line"></span> FEATURE ASSEMBLER PIPELINE</div>
      <h1 class="page-title">24-Feature Contract & Historical Window Assembly</h1>
      <p class="page-lede">Assemble the verified 24-feature vector for the V1.0 health-risk model with strict row-based rolling semantics and zero train-serving skew.</p>
    </div>

    <!-- Mode Selector Tabs -->
    <div class="tab-strip">
      <button class="tab-btn active" id="tab-stored-mode">Database-Backed Assembly</button>
      <button class="tab-btn" id="tab-adhoc-mode">Ad-Hoc Hourly Vector Assembler</button>
    </div>

    <!-- Mode 1: Stored Database Assembly -->
    <div id="view-stored-assembly" class="feature-mode-view">
      <div class="panel">
        <div class="panel-header">
          <h3>Assemble Features from Stored Observations</h3>
        </div>
        <div class="panel-body">
          <form id="stored-features-form" class="app-form">
            <div class="form-row">
              <div class="form-group">
                <label>Source Cow ID</label>
                <input type="text" id="stored-cow-id" value="COW_001" placeholder="e.g. COW_001" required />
              </div>
              <div class="form-group">
                <label>Target Date (T)</label>
                <input type="date" id="stored-target-date" value="${today}" required />
                <small class="field-hint">Leakage Guard strictly excludes observations after this date</small>
              </div>
              <div class="form-group">
                <label>Source System</label>
                <input type="text" id="stored-system" value="INRAE" required />
              </div>
              <div class="form-group align-end">
                <button type="submit" class="btn-primary">Assemble 24 Features</button>
              </div>
            </div>
          </form>
        </div>
      </div>
    </div>

    <!-- Mode 2: Ad-Hoc Assembly -->
    <div id="view-adhoc-assembly" class="feature-mode-view hidden">
      <div class="panel">
        <div class="panel-header">
          <h3>Assemble Features from Ad-Hoc Observations (In-Memory)</h3>
          <button class="btn-secondary btn-sm" id="btn-load-adhoc-sample">Load 8-Day Sample History</button>
        </div>
        <div class="panel-body">
          <form id="adhoc-features-form" class="app-form">
            <div class="form-row">
              <div class="form-group">
                <label>Target Cow ID</label>
                <input type="text" id="adhoc-cow-id" value="COW_001" required />
              </div>
              <div class="form-group">
                <label>Target Date</label>
                <input type="date" id="adhoc-target-date" value="${today}" required />
              </div>
            </div>
            <div class="form-group mt-2">
              <label>Hourly Observations Payload (JSON Array)</label>
              <textarea id="adhoc-json-input" rows="7" class="code-editor" placeholder="Paste array of hourly records..."></textarea>
            </div>
            <div class="form-actions">
              <button type="submit" class="btn-primary">Compute Ad-Hoc Vector</button>
            </div>
          </form>
        </div>
      </div>
    </div>

    <!-- Feature Vector Output Display -->
    <div class="panel mt-4">
      <div class="panel-header">
        <h3>Canonical 24-Feature Contract Vector</h3>
        <span class="badge mint" id="feature-status-badge">Awaiting Execution</span>
      </div>
      <div class="panel-body" id="feature-results-container">
        <div class="empty-state">
          Enter a cow ID and target date, then click <strong>Assemble 24 Features</strong> to view the full feature vector and metadata.
        </div>
      </div>
    </div>
  `;

  // Bind Events
  const tabStored = document.getElementById("tab-stored-mode");
  const tabAdhoc = document.getElementById("tab-adhoc-mode");
  const viewStored = document.getElementById("view-stored-assembly");
  const viewAdhoc = document.getElementById("view-adhoc-assembly");
  const storedForm = document.getElementById("stored-features-form");
  const adhocForm = document.getElementById("adhoc-features-form");
  const btnAdhocSample = document.getElementById("btn-load-adhoc-sample");

  tabStored.addEventListener("click", () => {
    tabStored.classList.add("active");
    tabAdhoc.classList.remove("active");
    viewStored.classList.remove("hidden");
    viewAdhoc.classList.add("hidden");
  });

  tabAdhoc.addEventListener("click", () => {
    tabAdhoc.classList.add("active");
    tabStored.classList.remove("active");
    viewAdhoc.classList.remove("hidden");
    viewStored.classList.add("hidden");
  });

  storedForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    await executeStoredAssembly();
  });

  adhocForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    await executeAdhocAssembly();
  });

  btnAdhocSample.addEventListener("click", () => {
    loadAdhocSample();
  });
}

async function executeStoredAssembly() {
  const container = document.getElementById("feature-results-container");
  const badge = document.getElementById("feature-status-badge");
  const cowId = document.getElementById("stored-cow-id").value.trim();
  const dateStr = document.getElementById("stored-target-date").value;
  const system = document.getElementById("stored-system").value.trim();

  container.innerHTML = `<div class="loading-spinner">Querying stored observations and constructing 7-day rolling window...</div>`;
  badge.textContent = "Processing...";
  badge.className = "badge amber";

  const res = await api.getStoredFeatures(cowId, dateStr, system);
  renderFeatureResults(res, container, badge);
}

async function executeAdhocAssembly() {
  const container = document.getElementById("feature-results-container");
  const badge = document.getElementById("feature-status-badge");
  const cowId = document.getElementById("adhoc-cow-id").value.trim();
  const dateStr = document.getElementById("adhoc-target-date").value;
  const rawJson = document.getElementById("adhoc-json-input").value.trim();

  if (!rawJson) {
    alert("Please provide JSON observations array");
    return;
  }

  let observations = [];
  try {
    observations = JSON.parse(rawJson);
  } catch (err) {
    alert("JSON parse error: " + err.message);
    return;
  }

  container.innerHTML = `<div class="loading-spinner">Assembling ad-hoc features from ${observations.length} observations...</div>`;
  badge.textContent = "Processing...";
  badge.className = "badge amber";

  const res = await api.assembleAdHocFeatures({
    target_cow_id: cowId,
    target_date: dateStr,
    observations,
  });

  renderFeatureResults(res, container, badge);
}

function loadAdhocSample() {
  const cowId = document.getElementById("adhoc-cow-id").value.trim() || "COW_001";
  const targetDate = new Date();
  const records = [];

  // Generate 8 consecutive days of 24h observations
  for (let dayOffset = 7; dayOffset >= 0; dayOffset--) {
    const d = new Date(targetDate);
    d.setDate(d.getDate() - dayOffset);
    const dateStr = d.toISOString().split("T")[0];

    for (let h = 1; h <= 24; h++) {
      records.push({
        source_cow_id: cowId,
        observation_date: dateStr,
        observation_hour: h,
        in_alleys: 500 + Math.sin(h) * 100,
        rest: 2200 - Math.sin(h) * 150,
        eat: 800 + Math.cos(h) * 80,
        activity_level: -100 + (dayOffset * 2) + Math.sin(h) * 20,
      });
    }
  }

  document.getElementById("adhoc-json-input").value = JSON.stringify(records, null, 2);
  window.showToast("Loaded 8-day hourly history (192 records) into ad-hoc panel.", "info");
}

function renderFeatureResults(res, container, badge) {
  if (!res.ok) {
    badge.textContent = "Assembly Failed";
    badge.className = "badge rose";
    container.innerHTML = `
      <div class="alert-box error">
        <strong>Feature Assembly Error:</strong>
        <p>${res.error || "Unable to assemble features."}</p>
        <div class="text-muted font-mono mt-2">HTTP ${res.status}</div>
      </div>
    `;
    return;
  }

  badge.textContent = "24/24 Verified";
  badge.className = "badge mint";

  const data = res.data;
  const features = data.features || {};

  container.innerHTML = `
    <!-- Metadata Bar -->
    <div class="feature-meta-bar">
      <div class="meta-item">
        <label>Animal ID</label>
        <strong>${data.source_cow_id}</strong>
      </div>
      <div class="meta-item">
        <label>Reference Date (T)</label>
        <strong class="font-mono">${data.observation_date}</strong>
      </div>
      <div class="meta-item">
        <label>Observed Hours</label>
        <strong>${data.observed_hours} / 24</strong>
      </div>
      <div class="meta-item">
        <label>Full Day (24h)?</label>
        <strong class="${data.has_full_day ? 'text-mint' : 'text-amber'}">${data.has_full_day ? 'YES' : 'NO (Partial)'}</strong>
      </div>
      <div class="meta-item">
        <label>History Available</label>
        <strong>${data.history_days_available} days</strong>
      </div>
      <div class="meta-item">
        <label>Sufficient History (≥3d)?</label>
        <strong class="${data.has_sufficient_history ? 'text-mint' : 'text-rose'}">${data.has_sufficient_history ? 'YES (Fitted)' : 'INSUFFICIENT (NaN)'}</strong>
      </div>
    </div>

    <!-- Canonical Feature Table -->
    <div class="section-title mt-4">Canonical 24 Features in V1.0 Sequence</div>
    <div class="table-responsive">
      <table class="data-table feature-table">
        <thead>
          <tr>
            <th>#</th>
            <th>Canonical Feature Name</th>
            <th>Type</th>
            <th>Value</th>
            <th>Interpretation</th>
          </tr>
        </thead>
        <tbody>
          ${CONFIG.CANONICAL_24_FEATURES.map((featName, idx) => {
            const val = features[featName];
            const isNull = val === null || val === undefined;
            const formatted = isNull ? '<span class="text-muted">null (Imputed at model runtime)</span>' : (typeof val === 'number' ? val.toFixed(4) : val);
            
            let group = "Daily Base";
            if (featName.includes("change")) group = "1-Day Change";
            else if (featName.includes("prior_mean")) group = "7-Day Prior Mean";
            else if (featName.includes("deviation")) group = "7-Day Deviation";
            else if (featName.includes("prior_std")) group = "7-Day Prior Std";
            else if (["day_of_week", "month", "has_full_day"].includes(featName)) group = "Temporal / Flag";

            return `
              <tr>
                <td class="font-mono text-muted">${idx + 1}</td>
                <td><code class="feature-code">${featName}</code></td>
                <td><span class="pill-sm">${group}</span></td>
                <td class="font-mono text-end ${isNull ? '' : 'text-mint font-bold'}">${formatted}</td>
                <td class="text-muted text-sm">${getFeatureDesc(featName)}</td>
              </tr>
            `;
          }).join('')}
        </tbody>
      </table>
    </div>
  `;
}

function getFeatureDesc(name) {
  if (name === "IN_ALLEYS") return "Mean seconds/hour spent in alleys on day T";
  if (name === "REST") return "Mean seconds/hour spent resting on day T";
  if (name === "EAT") return "Mean seconds/hour spent eating on day T";
  if (name === "ACTIVITY_LEVEL") return "Mean sensor delta reading on day T";
  if (name === "observed_hours") return "Count of valid unique hours recorded on day T (1..24)";
  if (name.includes("_change")) return "Difference between day T and prior recorded observation row";
  if (name.includes("_prior_mean_7d")) return "Mean of up to 7 prior chronological cow-days (min 3 required)";
  if (name.includes("_deviation_7d")) return "Day T value minus prior 7-day mean";
  if (name.includes("_prior_std_7d")) return "Population standard deviation (ddof=0) of prior 7 days";
  if (name === "day_of_week") return "Day of week (0.0 = Mon ... 6.0 = Sun)";
  if (name === "month") return "Calendar month (1.0 ... 12.0)";
  if (name === "has_full_day") return "Binary flag: 1.0 if observed_hours == 24 else 0.0";
  return "Canonical feature";
}
