/**
 * Model Information & Scientific Provenance Component:
 * Displays dataset lineage, V1.0 model architecture, held-out evaluation metrics,
 * 24-feature contract, engineering risk bands, and non-diagnostic boundaries.
 */
import { CONFIG } from "../config.js";

export function renderModelInfo(container) {
  container.innerHTML = `
    <div class="page-header">
      <div class="eyebrow"><span class="eyebrow-line"></span> SCIENTIFIC EVIDENCE & PROVENANCE</div>
      <h1 class="page-title">ML Model & Dataset Architecture</h1>
      <p class="page-lede">Complete scientific provenance, training methodology, engineering risk thresholds, and held-out evaluation evidence for the V1.0 production baseline.</p>
    </div>

    <!-- Mandatory Decision-Support Disclaimer -->
    <div class="disclaimer-banner">
      <div class="disclaimer-icon">⚠️</div>
      <div class="disclaimer-content">
        <strong>VETERINARY & CLINICAL DISCLAIMER:</strong>
        <p>${CONFIG.DECISION_SUPPORT_DISCLAIMER}</p>
      </div>
    </div>

    <!-- Overview Grid -->
    <div class="stats-grid">
      <div class="stat-card mint">
        <div class="stat-meta">
          <div class="stat-label">Production Model</div>
          <div class="stat-value small font-mono">${CONFIG.PRODUCTION_MODEL_VERSION}</div>
          <div class="stat-note">Logistic Regression (Balanced, Seed 42)</div>
        </div>
      </div>

      <div class="stat-card blue">
        <div class="stat-meta">
          <div class="stat-label">Source Dataset</div>
          <div class="stat-value small font-mono">INRAE Dataset 4 (v1.1)</div>
          <div class="stat-note">DOI: 10.15454/52J8YS</div>
        </div>
      </div>

      <div class="stat-card amber">
        <div class="stat-meta">
          <div class="stat-label">Held-Out Test Recall</div>
          <div class="stat-value">50.56%</div>
          <div class="stat-note">59 Held-Out Animals (Zero Overlap)</div>
        </div>
      </div>

      <div class="stat-card rose">
        <div class="stat-meta">
          <div class="stat-label">Held-Out Precision</div>
          <div class="stat-value">2.62%</div>
          <div class="stat-note">High False-Positive Screening Rate</div>
        </div>
      </div>
    </div>

    <!-- Engineering Risk Thresholds Section -->
    <div class="panel mt-4">
      <div class="panel-header">
        <h3>Verified Engineering Risk-Level Thresholds</h3>
        <span class="badge mint">HEALTH-RISK CONTRACT</span>
      </div>
      <div class="panel-body">
        <p class="text-sm text-muted mb-3">
          Risk classification follows the verified backend engineering contract defined in <code>backend/app/core/config.py</code>
          and <code>backend/app/ml/health_risk.py</code>. These thresholds categorize continuous model probabilities into decision-support tiers:
        </p>
        <table class="data-table">
          <thead>
            <tr>
              <th>Risk Level</th>
              <th>Probability Range</th>
              <th>Alert Severity</th>
              <th>Operational Recommendation</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td><span class="badge mint">LOW</span></td>
              <td class="font-mono text-mint">risk_probability &lt; 0.33</td>
              <td><span class="badge blue">info</span></td>
              <td>Continue routine monitoring and maintain normal observation schedules.</td>
            </tr>
            <tr>
              <td><span class="badge amber">MEDIUM</span></td>
              <td class="font-mono text-amber">0.33 &le; risk_probability &lt; 0.66</td>
              <td><span class="badge amber">warning</span></td>
              <td>Review animal's recent activity history and health records more closely; increase observation.</td>
            </tr>
            <tr>
              <td><span class="badge rose">HIGH</span></td>
              <td class="font-mono text-rose">risk_probability &ge; 0.66</td>
              <td><span class="badge rose">danger</span></td>
              <td>Prompt review of activity and health records; veterinary assessment if concerning signs present.</td>
            </tr>
          </tbody>
        </table>
        <div class="callout-box mt-3 text-xs text-muted">
          <strong>Notice:</strong> Engineering risk bands are mathematical probability classifications for screening decision support; they are not veterinary clinical diagnostic thresholds.
        </div>
      </div>
    </div>

    <!-- Detailed Evidence Panels -->
    <div class="split-view mt-4">
      <!-- Architecture & Pipeline -->
      <div class="panel">
        <div class="panel-header">
          <h3>V1.0 Pipeline Architecture</h3>
          <span class="badge mint">IMMUTABLE BASELINE</span>
        </div>
        <div class="panel-body">
          <div class="provenance-flow">
            <div class="flow-step">
              <strong>1. Raw Observations:</strong>
              <p class="text-sm text-muted">Continuous hourly sensor records (IN_ALLEYS, REST, EAT in seconds/hr; ACTIVITY_LEVEL as sensor delta). Hours 1–24 strictly preserved from INRAE Dataset 4.</p>
            </div>
            <div class="flow-step">
              <strong>2. Cow-Day Aggregation:</strong>
              <p class="text-sm text-muted">Arithmetic means grouped by (source animal ID, observation date). observed_hours (1..24) and has_full_day binary flag computed.</p>
            </div>
            <div class="flow-step">
              <strong>3. Historical Window (Row-Based):</strong>
              <p class="text-sm text-muted">shift(1).rolling(7, min_periods=3) over chronological cow-day rows. Population standard deviation ddof=0. Rejects all future dates.</p>
            </div>
            <div class="flow-step">
              <strong>4. Preprocessing Bundle:</strong>
              <p class="text-sm text-muted">SimpleImputer(strategy='median') + StandardScaler() fitted strictly on training partition.</p>
            </div>
            <div class="flow-step">
              <strong>5. Classifier:</strong>
              <p class="text-sm text-muted">LogisticRegression(class_weight='balanced', max_iter=1000, random_state=42).</p>
            </div>
          </div>
        </div>
      </div>

      <!-- Evaluation Metrics & Confusion Matrix -->
      <div class="panel">
        <div class="panel-header">
          <h3>Held-Out Test Partition Metrics (59 Cows, 16,962 Days)</h3>
        </div>
        <div class="panel-body">
          <table class="data-table">
            <thead>
              <tr>
                <th>Metric</th>
                <th>V1.0 Baseline Value</th>
                <th>Standard</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td><strong>Recall (Sensitivity)</strong></td>
                <td class="text-mint font-bold font-mono">0.5056 (50.6%)</td>
                <td class="text-muted">Primary selection metric</td>
              </tr>
              <tr>
                <td><strong>ROC-AUC</strong></td>
                <td class="font-mono">0.6456</td>
                <td class="text-muted">Discriminative ability</td>
              </tr>
              <tr>
                <td><strong>Accuracy</strong></td>
                <td class="font-mono">0.6936 (69.4%)</td>
                <td class="text-muted">Overall agreement</td>
              </tr>
              <tr>
                <td><strong>Precision</strong></td>
                <td class="text-rose font-bold font-mono">0.0262 (2.6%)</td>
                <td class="text-muted">Low base-rate consequence</td>
              </tr>
              <tr>
                <td><strong>F1-Score</strong></td>
                <td class="font-mono">0.0497</td>
                <td class="text-muted">Harmonic mean</td>
              </tr>
            </tbody>
          </table>

          <div class="mt-3">
            <strong>Held-Out Confusion Matrix:</strong>
            <div class="confusion-box mt-1">
              <div class="cm-cell"><label>True Negative (TN)</label><strong>11,629</strong></div>
              <div class="cm-cell"><label>False Positive (FP)</label><strong class="text-amber">5,064</strong></div>
              <div class="cm-cell"><label>False Negative (FN)</label><strong class="text-rose">133</strong></div>
              <div class="cm-cell"><label>True Positive (TP)</label><strong class="text-mint">136</strong></div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Candidate V1.1 Status Section -->
    <div class="panel mt-4">
      <div class="panel-header">
        <h3>V1.1 Evaluation Candidate Status</h3>
        <span class="badge amber">RESEARCH CANDIDATE ONLY</span>
      </div>
      <div class="panel-body">
        <p class="text-sm">
          System evaluation compared candidate V1.1 architectures (Decision Tree, Random Forest, Gradient Boosting, Logistic Regression).
          Under the recall-first engineering policy, balanced Logistic Regression was selected as the optimal architecture.
        </p>
        <p class="text-sm text-muted">
          <strong>Production Status:</strong> V1.1 is preserved in separate joblib artifacts (<code>health_risk_model_health-risk-model-inrae-v1.1.joblib</code>) for research comparison.
          <strong>V1.1 is NOT active in production.</strong> Production defaults to <code>${CONFIG.PRODUCTION_MODEL_VERSION}</code> in <code>backend/app/core/config.py</code>.
        </p>
      </div>
    </div>
  `;
}
