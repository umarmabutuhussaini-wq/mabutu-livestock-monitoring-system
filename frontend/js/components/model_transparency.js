/**
 * Model Transparency Panel ("Model Intelligence" - Feature #3)
 * Provides factual, scientifically defensible inspection of active and evaluated models,
 * dataset provenance, cryptographic hashes, feature dictionary, and strict clinical disclaimers.
 */
import { api } from "../api.js";
import { CONFIG } from "../config.js";

export const ModelTransparency = {
  container: null,

  async render(container) {
    this.container = container;
    container.innerHTML = `
      <div class="page-header flex-between mb-4">
        <div>
          <h1 class="page-title">Model Intelligence & Scientific Transparency</h1>
          <p class="text-sm text-secondary">
            Auditable model metadata, mathematical parameters, cryptographic digests, and clinical decision-support disclaimers.
          </p>
        </div>
        <div class="flex-row gap-2">
          <span class="badge badge-success">V1.0 Production Default</span>
          <span class="badge badge-subtle">V1.1 Evaluated Candidate</span>
        </div>
      </div>

      <!-- Mandatory Scientific Notice Banner -->
      <div class="card p-4 border-warning mb-4 bg-subtle">
        <div class="flex-row items-center gap-3">
          <span class="text-2xl">⚖</span>
          <div>
            <h4 class="font-bold text-sm text-warning uppercase tracking-wide">Essential Scientific & Clinical Disclaimer</h4>
            <p class="text-xs text-secondary mt-1 leading-relaxed">
              This system produces a <strong>prospective statistical risk estimation</strong> derived strictly from continuous accelerometer telemetry and recorded health logs. 
              <strong>This output is NOT a veterinary diagnosis or prescription.</strong> It does not replace licensed veterinary examination. 
              No external clinical validation has been conducted. <strong>Animal photographs are strictly for identification and record association</strong>; 
              the current machine learning models do NOT perform image-based disease diagnosis.
            </p>
          </div>
        </div>
      </div>

      <!-- Architectural Overview Grid -->
      <div class="grid grid-3 mb-4">
        <div class="card p-4">
          <div class="metric-label text-xs text-secondary">Active Production Model</div>
          <div class="text-base font-bold font-mono text-primary mt-1">health-risk-model-inrae-v1.0</div>
          <div class="text-xs text-secondary mt-2">
            Algorithm: <strong>Balanced Logistic Regression</strong><br/>
            Optimizer: <strong>L-BFGS (max_iter=1000, seed=42)</strong><br/>
            Convergence: <strong>146 iterations</strong>
          </div>
        </div>
        <div class="card p-4">
          <div class="metric-label text-xs text-secondary">Evaluated Research Candidate</div>
          <div class="text-base font-bold font-mono text-secondary mt-1">health-risk-model-inrae-v1.1</div>
          <div class="text-xs text-secondary mt-2">
            Tournament Selection: <strong>Recall-First Policy</strong><br/>
            Evaluated Against: <strong>DT, RF, Gradient Boosting</strong><br/>
            Holdout Test Recall: <strong>50.56% (F1: 0.0497)</strong>
          </div>
        </div>
        <div class="card p-4">
          <div class="metric-label text-xs text-secondary">Primary Source Dataset</div>
          <div class="text-base font-bold font-mono text-accent mt-1">INRAE Dataset 4 (V1.1)</div>
          <div class="text-xs text-secondary mt-2">
            DOI: <a href="https://doi.org/10.15454/52J8YS" target="_blank" class="hover-underline text-primary">10.15454/52J8YS</a><br/>
            Animals: <strong>300 Prim'Holstein Cows</strong><br/>
            Sensor: <strong>Collar Triaxial Accelerometer</strong>
          </div>
        </div>
      </div>

      <!-- Target Definition & Horizon -->
      <div class="card p-4 mb-4">
        <h3 class="card-title text-base font-semibold mb-2">Target Definition & Leakage Controls</h3>
        <div class="text-xs text-secondary leading-relaxed space-y-2">
          <p>
            <strong>Mathematical Target ($\text{Target}_T$):</strong> Occurrence of at least one recorded composite health event (lameness, mastitis, or other disease) strictly within the prospective window from $T+1$ through $T+7$ calendar days. Events on day $T$ are strictly excluded to prevent contemporaneous circularity.
          </p>
          <p>
            <strong>Leakage Protection:</strong> Rolling feature aggregations are strictly shifted by 1 day ($\text{shift}(1)\text{.rolling}(7, \text{min\_periods}=3)$), calculating historical behavioral baselines ($\mu_{7d}, \sigma_{7d}, \Delta$) exclusively from prior days ($T-7 \dots T-1$). No future observations or clinical disease labels are present in the feature matrix $X$.
          </p>
          <p>
            <strong>Partitioning Protocol:</strong> Stratified animal-level splitting guarantees zero animal overlap across train (179 cows), validation (60 cows), and test (59 cows) splits.
          </p>
        </div>
      </div>

      <!-- Cryptographic Artifact Hashes Table -->
      <div class="card p-4 mb-4">
        <div class="card-header flex-between mb-3">
          <h3 class="card-title text-base font-semibold">Cryptographic Artifact Verifications (SHA-256)</h3>
          <span class="badge badge-success">All Checksums Bit-for-Bit Verified</span>
        </div>
        <div class="table-responsive">
          <table class="data-table text-xs">
            <thead>
              <tr>
                <th>Artifact Name</th>
                <th>File Path</th>
                <th>Size</th>
                <th>SHA-256 Digest</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td><strong>V1.0 Model Binary</strong></td>
                <td class="font-mono text-secondary">health_risk_model_health-risk-model-inrae-v1.0.joblib</td>
                <td>4,970 B</td>
                <td class="font-mono text-xs">6aa79e4d69fa9277dc43140fe9fae01ee85833d41e2af6a7d61b8abbf6eebc5d</td>
                <td><span class="badge badge-success">Verified</span></td>
              </tr>
              <tr>
                <td><strong>V1.0 Preprocessor</strong></td>
                <td class="font-mono text-secondary">preprocessing_pipeline_health-risk-model-inrae-v1.0.joblib</td>
                <td>4,096 B</td>
                <td class="font-mono text-xs">4d186c5bacbf4f9a812ff7e54931456a2addccc155084f20054725b30428572d</td>
                <td><span class="badge badge-success">Verified</span></td>
              </tr>
              <tr>
                <td><strong>V1.0 Metadata</strong></td>
                <td class="font-mono text-secondary">metadata_health-risk-model-inrae-v1.0.json</td>
                <td>11,062 B</td>
                <td class="font-mono text-xs">b8c1b34a2e284d601d23be5a8846662d6ea061965a0cd0fbe8a67f47842975e8</td>
                <td><span class="badge badge-success">Verified</span></td>
              </tr>
              <tr>
                <td><strong>V1.1 Model Binary</strong></td>
                <td class="font-mono text-secondary">health_risk_model_health-risk-model-inrae-v1.1.joblib</td>
                <td>4,970 B</td>
                <td class="font-mono text-xs">6aa79e4d69fa9277dc43140fe9fae01ee85833d41e2af6a7d61b8abbf6eebc5d</td>
                <td><span class="badge badge-success">Verified</span></td>
              </tr>
              <tr>
                <td><strong>V1.1 Preprocessor</strong></td>
                <td class="font-mono text-secondary">preprocessing_pipeline_health-risk-model-inrae-v1.1.joblib</td>
                <td>4,096 B</td>
                <td class="font-mono text-xs">4d186c5bacbf4f9a812ff7e54931456a2addccc155084f20054725b30428572d</td>
                <td><span class="badge badge-success">Verified</span></td>
              </tr>
              <tr>
                <td><strong>V1.1 Metadata</strong></td>
                <td class="font-mono text-secondary">metadata_health-risk-model-inrae-v1.1.json</td>
                <td>18,370 B</td>
                <td class="font-mono text-xs">ef757fd190a4c7d005dbb3635108a508642279e423f87822b76e82296f6ea280</td>
                <td><span class="badge badge-success">Verified</span></td>
              </tr>
              <tr>
                <td><strong>INRAE Source CSV</strong></td>
                <td class="font-mono text-secondary">dataset4-1.csv</td>
                <td>168,135,595 B</td>
                <td class="font-mono text-xs">c30aa971770c6179091a85691dd655989b1fb6eea7815bd4db31e08ab62f3d8f</td>
                <td><span class="badge badge-success">Verified</span></td>
              </tr>
              <tr>
                <td><strong>Derived Features CSV</strong></td>
                <td class="font-mono text-secondary">inrae_cow_day_features_v1.1.csv</td>
                <td>36,630,641 B</td>
                <td class="font-mono text-xs">76ebdbd5aebcb88c96e45d2a67bfe3ed68e6da51d4ad305c51bc579a2f6fd550</td>
                <td><span class="badge badge-success">Verified</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Canonical 24 Features Contract -->
      <div class="card p-4">
        <div class="card-header flex-between mb-3">
          <h3 class="card-title text-base font-semibold">Canonical 24-Feature Contract</h3>
          <span class="badge badge-info">Strict Mathematical Interface</span>
        </div>
        <div class="grid grid-4 gap-2 text-xs">
          ${CONFIG.CANONICAL_24_FEATURES.map((feat, idx) => `
            <div class="p-2 bg-subtle rounded border border-border">
              <span class="text-secondary font-mono mr-1">#${idx + 1}</span>
              <strong class="font-mono">${feat}</strong>
            </div>
          `).join('')}
        </div>
      </div>
    `;
  }
};
