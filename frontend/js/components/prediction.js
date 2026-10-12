/**
 * Health-Risk Prediction Component:
 * Runs read-only V1.0 model inference against stored activity data or direct 24-feature vector,
 * renders non-diagnostic risk bands, and prominently displays mandatory clinical disclaimers.
 */
import { api } from "../api.js";
import { CONFIG } from "../config.js";

export function renderPrediction(container) {
  const today = new Date().toISOString().split("T")[0];

  container.innerHTML = `
    <div class="page-header">
      <div class="eyebrow"><span class="eyebrow-line"></span> HEALTH-RISK PREDICTION</div>
      <h1 class="page-title">V1.0 Health-Risk Prediction</h1>
      <p class="page-lede">Execute read-only inference through the production V1.0 Logistic Regression pipeline using stored cow-day observations or direct 24-feature vectors.</p>
    </div>

    <!-- Mandatory Decision-Support Disclaimer -->
    <div class="disclaimer-banner">
      <div class="disclaimer-icon">⚠️</div>
      <div class="disclaimer-content">
        <strong>VETERINARY & CLINICAL DISCLAIMER:</strong>
        <p>${CONFIG.DECISION_SUPPORT_DISCLAIMER}</p>
      </div>
    </div>

    <!-- Prediction Mode Selector -->
    <div class="tab-strip mb-3">
      <button class="tab-btn active" id="tab-pred-stored">Stored Cow Observations</button>
      <button class="tab-btn" id="tab-pred-direct">Direct 24-Feature Vector</button>
    </div>

    <div class="split-view">
      <!-- Input Panel -->
      <div class="panel">
        <div class="panel-header">
          <h3 id="pred-input-heading">Request Health-Risk Inference</h3>
        </div>
        <div class="panel-body">
          <!-- Mode 1: Stored Cow Activity Form -->
          <form id="prediction-stored-form" class="app-form">
            <div class="form-group">
              <label>Source Cow ID</label>
              <input type="text" id="pred-cow-id" value="COW_001" placeholder="e.g. COW_001" required />
            </div>

            <div class="form-group">
              <label>Reference Date (T)</label>
              <input type="date" id="pred-target-date" value="${today}" required />
              <small class="field-hint">Target horizon evaluates potential health events occurring in T+1 through T+7</small>
            </div>

            <div class="form-group">
              <label>Source System</label>
              <input type="text" id="pred-system" value="INRAE" required />
            </div>

            <div class="form-group">
              <label>Active Production Model</label>
              <input type="text" value="${CONFIG.PRODUCTION_MODEL_VERSION}" disabled class="input-disabled" />
              <small class="field-hint text-mint">IMMUTABLE PRODUCTION BASELINE</small>
            </div>

            <div class="form-actions">
              <button type="submit" class="btn-primary" id="btn-run-stored-pred">Evaluate Stored Activity</button>
            </div>
          </form>

          <!-- Mode 2: Direct 24-Feature Vector Form -->
          <form id="prediction-direct-form" class="app-form hidden">
            <div class="form-group">
              <label>24 Feature Values (JSON Object)</label>
              <textarea id="pred-features-json" rows="8" class="code-editor" placeholder='{"IN_ALLEYS": 500, "REST": 2000, "EAT": 800, ...}'></textarea>
              <button type="button" class="btn-outline btn-sm mt-1" id="btn-load-pred-sample">Load Canonical 24-Feature Sample</button>
            </div>

            <div class="form-group">
              <label>Active Production Model</label>
              <input type="text" value="${CONFIG.PRODUCTION_MODEL_VERSION}" disabled class="input-disabled" />
              <small class="field-hint text-mint">IMMUTABLE PRODUCTION BASELINE</small>
            </div>

            <div class="form-actions">
              <button type="submit" class="btn-primary" id="btn-run-direct-pred">Evaluate Direct Features</button>
            </div>
          </form>
        </div>
      </div>

      <!-- Result Card -->
      <div class="panel">
        <div class="panel-header">
          <h3>Inference Result & Risk Signal</h3>
          <span class="badge mint" id="pred-status-pill">Ready</span>
        </div>
        <div class="panel-body" id="prediction-result-container">
          <div class="empty-state">
            Select an animal or feature vector, then click <strong>Evaluate</strong> to execute inference.
          </div>
        </div>
      </div>
    </div>
  `;

  // Bind Mode Switching
  const tabStored = document.getElementById("tab-pred-stored");
  const tabDirect = document.getElementById("tab-pred-direct");
  const storedForm = document.getElementById("prediction-stored-form");
  const directForm = document.getElementById("prediction-direct-form");
  const heading = document.getElementById("pred-input-heading");

  tabStored.addEventListener("click", () => {
    tabStored.classList.add("active");
    tabDirect.classList.remove("active");
    storedForm.classList.remove("hidden");
    directForm.classList.add("hidden");
    heading.textContent = "Request Health-Risk Inference (Stored Activity)";
  });

  tabDirect.addEventListener("click", () => {
    tabDirect.classList.add("active");
    tabStored.classList.remove("active");
    directForm.classList.remove("hidden");
    storedForm.classList.add("hidden");
    heading.textContent = "Request Health-Risk Inference (Direct Features)";
  });

  // Load sample features
  document.getElementById("btn-load-pred-sample").addEventListener("click", () => {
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
    document.getElementById("pred-features-json").value = JSON.stringify(sample, null, 2);
  });

  // Form Submissions
  storedForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    await executeStoredPrediction();
  });

  directForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    await executeDirectPrediction();
  });
}

async function executeStoredPrediction() {
  const container = document.getElementById("prediction-result-container");
  const pill = document.getElementById("pred-status-pill");
  const cowId = document.getElementById("pred-cow-id").value.trim();
  const dateStr = document.getElementById("pred-target-date").value;
  const system = document.getElementById("pred-system").value.trim();

  container.innerHTML = `<div class="loading-spinner">Executing V1.0 model inference...</div>`;
  pill.textContent = "Inferring...";
  pill.className = "badge amber";

  const res = await api.predictStoredActivity(cowId, dateStr, system);
  renderPredictionResult(res, container, pill);
}

async function executeDirectPrediction() {
  const container = document.getElementById("prediction-result-container");
  const pill = document.getElementById("pred-status-pill");
  const rawJson = document.getElementById("pred-features-json").value.trim();

  if (!rawJson) {
    alert("Please enter feature values or click 'Load Canonical 24-Feature Sample'.");
    return;
  }

  let features = null;
  try {
    features = JSON.parse(rawJson);
  } catch (err) {
    alert("Invalid JSON format: " + err.message);
    return;
  }

  container.innerHTML = `<div class="loading-spinner">Executing direct V1.0 inference...</div>`;
  pill.textContent = "Inferring...";
  pill.className = "badge amber";

  const res = await api.predictHealthRiskDirect(features);
  renderPredictionResult(res, container, pill);
}

function renderPredictionResult(res, container, pill) {
  if (!res.ok) {
    pill.textContent = "Inference Failed";
    pill.className = "badge rose";
    container.innerHTML = `
      <div class="alert-box error">
        <strong>Prediction Error:</strong>
        <p>${res.error || "Unable to compute prediction."}</p>
        <div class="text-muted font-mono mt-2">HTTP ${res.status}</div>
      </div>
    `;
    return;
  }

  pill.textContent = "Completed";
  pill.className = "badge mint";

  const data = res.data;
  const probPercent = (data.risk_probability * 100).toFixed(1);

  // Canonical Backend Risk Levels: "low" (< 0.33), "medium" (0.33..0.66), "high" (>= 0.66)
  const rawRiskLevel = (data.risk_level || CONFIG.classifyRiskLevel(data.risk_probability)).toLowerCase();
  
  let levelColor = "mint";
  if (rawRiskLevel === "medium" || rawRiskLevel === "moderate" || rawRiskLevel === "warning") {
    levelColor = "amber";
  } else if (rawRiskLevel === "high" || rawRiskLevel === "danger") {
    levelColor = "rose";
  }

  const featureCount = data.feature_count || (data.features ? Object.keys(data.features).length : 24);
  const disclaimerText = data.recommendation?.disclaimer || data.disclaimer || CONFIG.DECISION_SUPPORT_DISCLAIMER;

  container.innerHTML = `
    <div class="prediction-card">
      <div class="pred-summary">
        <div class="risk-gauge-wrap">
          <div class="risk-gauge ${levelColor}">
            <div class="gauge-value">${probPercent}%</div>
            <div class="gauge-label">ML Risk Probability</div>
          </div>
        </div>

        <div class="pred-badges">
          <div class="pred-row">
            <span class="text-muted">Assigned Risk Band:</span>
            <span class="badge ${levelColor} large">${rawRiskLevel.toUpperCase()}</span>
          </div>
          <div class="pred-row">
            <span class="text-muted">Engineering Threshold:</span>
            <span class="font-mono text-xs text-muted">Low &lt; 0.33 | Medium 0.33–0.66 | High &ge; 0.66</span>
          </div>
          <div class="pred-row">
            <span class="text-muted">Binary Prediction:</span>
            <span class="badge ${data.prediction === 1 ? 'rose' : 'mint'}">${data.prediction === 1 ? 'FLAGGED (1)' : 'NORMAL (0)'}</span>
          </div>
          <div class="pred-row">
            <span class="text-muted">Model Version:</span>
            <code class="font-mono text-mint">${data.model_version}</code>
          </div>
          <div class="pred-row">
            <span class="text-muted">Features Used:</span>
            <strong>${featureCount} canonical features</strong>
          </div>
        </div>
      </div>

      <!-- Target Definition -->
      <div class="callout-box mt-3">
        <strong>Target Definition (Horizon T+1 .. T+7):</strong>
        <p class="text-sm">${data.target_definition}</p>
      </div>

      <!-- Interpretation Guidance if present -->
      ${data.interpretation ? `
        <div class="callout-box mt-2">
          <strong>Interpretation:</strong>
          <p class="text-sm text-muted">${data.interpretation}</p>
        </div>
      ` : ''}

      <!-- Mandatory Prominent Disclaimer -->
      <div class="disclaimer-sub-banner mt-3">
        <strong>Important Notice:</strong>
        <p class="text-xs text-muted">${disclaimerText}</p>
      </div>
    </div>
  `;
}
