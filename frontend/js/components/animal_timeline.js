/**
 * Animal Health Timeline (Feature #2)
 * Chronological longitudinal event stream connecting health records, telemetry alerts,
 * veterinary interventions, and prospective ML risk predictions.
 */
import { api } from "../api.js";
import { CONFIG } from "../config.js";

export const AnimalTimeline = {
  container: null,
  currentAnimalId: 1,

  async render(container, animalId = null) {
    this.container = container;
    if (animalId) {
      this.currentAnimalId = animalId;
    }

    container.innerHTML = `
      <div class="page-header flex-between mb-4">
        <div>
          <h1 class="page-title">Longitudinal Animal Health Timeline</h1>
          <p class="text-sm text-secondary">
            Continuous multi-modal health records, accelerometry observations, and veterinary care timeline.
          </p>
        </div>
        <div class="flex-row gap-2">
          <div class="search-input-wrap">
            <input type="number" id="timeline-animal-id-input" class="form-input text-sm" placeholder="Animal Database ID" value="${this.currentAnimalId}" min="1" style="width: 160px;" />
          </div>
          <button id="btn-load-timeline" class="btn btn-primary btn-sm">Load History</button>
        </div>
      </div>

      <!-- Main Animal Header Card -->
      <div id="timeline-animal-header" class="card p-4 mb-4">
        <div class="loading-state text-sm text-secondary p-4">Loading animal record profile...</div>
      </div>

      <!-- Chronological Stream -->
      <div class="card p-4">
        <div class="card-header flex-between mb-4">
          <h3 class="card-title text-base font-semibold">Longitudinal Event Stream</h3>
          <span id="timeline-event-count" class="badge badge-info">0 Events</span>
        </div>
        <div id="timeline-stream-container" class="timeline-stream">
          <div class="loading-state text-sm text-secondary p-4">Connecting chronological data stream...</div>
        </div>
      </div>
    `;

    this.bindEvents();
    await this.loadTimeline(this.currentAnimalId);
  },

  bindEvents() {
    const btn = document.getElementById("btn-load-timeline");
    const input = document.getElementById("timeline-animal-id-input");
    if (btn && input) {
      btn.addEventListener("click", () => {
        const id = parseInt(input.value, 10);
        if (id > 0) {
          this.currentAnimalId = id;
          this.loadTimeline(id);
        }
      });
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          btn.click();
        }
      });
    }
  },

  async loadTimeline(livestockId) {
    const headerEl = document.getElementById("timeline-animal-header");
    const streamEl = document.getElementById("timeline-stream-container");
    const countBadge = document.getElementById("timeline-event-count");

    if (headerEl) headerEl.innerHTML = `<div class="loading-state text-sm text-secondary p-4">Loading animal record profile...</div>`;
    if (streamEl) streamEl.innerHTML = `<div class="loading-state text-sm text-secondary p-4">Connecting chronological data stream...</div>`;

    try {
      const res = await api.getAnimalTimeline(livestockId);
      if (!res.ok) {
        this.renderError(res.error || `Animal record ID ${livestockId} could not be retrieved.`);
        return;
      }

      const { animal, total_events, timeline } = res.data;

      // Render Animal Header
      if (headerEl) {
        headerEl.innerHTML = `
          <div class="flex-between flex-wrap gap-4">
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
                </div>
                <div class="text-xs text-secondary mt-1">
                  <strong>Name:</strong> ${escapeHtml(animal.name || 'Unnamed')} | 
                  <strong>Breed:</strong> ${escapeHtml(animal.breed || animal.species || 'Prim\'Holstein')} | 
                  <strong>Sex:</strong> ${escapeHtml(animal.sex || 'Female')} | 
                  <strong>DOB:</strong> ${animal.date_of_birth || 'N/A'}
                </div>
              </div>
            </div>
            <div class="animal-photo-disclaimer text-right max-w-sm">
              <span class="badge badge-subtle mb-1">PROVENANCE NOTICE</span>
              <p class="text-xs text-secondary">
                ${escapeHtml(animal.photo_disclaimer)}
              </p>
            </div>
          </div>
        `;
      }

      if (countBadge) {
        countBadge.textContent = `${total_events} Recorded Events`;
      }

      // Render Timeline Stream
      if (streamEl) {
        if (!timeline || timeline.length === 0) {
          streamEl.innerHTML = `<div class="empty-state p-6 text-center text-secondary">No recorded health, vaccination, or telemetry events found for this animal.</div>`;
          return;
        }

        streamEl.innerHTML = `
          <div class="timeline-nodes">
            ${timeline.map(ev => this.renderEventNode(ev)).join('')}
          </div>
        `;
      }
    } catch (err) {
      this.renderError(err.message || "Failed to load animal timeline.");
    }
  },

  renderEventNode(ev) {
    const typeIcons = {
      health_record: "🩺",
      vaccination: "💉",
      treatment: "💊",
      veterinary_review: "📋",
      prediction: "📊",
      alert: "🚨"
    };

    const typeBadges = {
      health_record: "badge-info",
      vaccination: "badge-success",
      treatment: "badge-warning",
      veterinary_review: "badge-primary",
      prediction: "badge-indigo",
      alert: "badge-danger"
    };

    const icon = typeIcons[ev.type] || "•";
    const badge = typeBadges[ev.type] || "badge-subtle";

    return `
      <div class="timeline-item timeline-type-${ev.type}">
        <div class="timeline-marker">${icon}</div>
        <div class="timeline-content card p-3 mb-3">
          <div class="flex-between mb-1">
            <div class="flex-row items-center gap-2">
              <span class="badge ${badge} text-xs uppercase">${ev.type.replace('_', ' ')}</span>
              <strong class="text-sm font-semibold">${escapeHtml(ev.title)}</strong>
            </div>
            <span class="text-xs text-secondary font-mono">${ev.date || 'Undated'}</span>
          </div>
          <p class="text-xs text-secondary mb-2">${escapeHtml(ev.details)}</p>
          
          ${ev.metrics ? `
            <div class="flex-row gap-3 text-xs bg-subtle p-2 rounded">
              ${ev.metrics.body_temp_c ? `<span>Temp: <strong>${ev.metrics.body_temp_c}&deg;C</strong></span>` : ''}
              ${ev.metrics.heart_rate_bpm ? `<span>HR: <strong>${ev.metrics.heart_rate_bpm} bpm</strong></span>` : ''}
              ${ev.metrics.respiratory_rate ? `<span>Resp: <strong>${ev.metrics.respiratory_rate} /min</strong></span>` : ''}
              ${ev.metrics.daily_health_score !== null && ev.metrics.daily_health_score !== undefined ? `<span>Health Score: <strong>${ev.metrics.daily_health_score}/100</strong></span>` : ''}
            </div>
          ` : ''}

          ${ev.disclaimer ? `
            <div class="text-2xs text-muted mt-1 italic">${escapeHtml(ev.disclaimer)}</div>
          ` : ''}
        </div>
      </div>
    `;
  },

  renderError(msg) {
    const streamEl = document.getElementById("timeline-stream-container");
    if (streamEl) {
      streamEl.innerHTML = `
        <div class="empty-state p-6 text-center text-danger">
          <div class="mb-2 font-bold">⚠ Timeline Unavailable</div>
          <p class="text-xs text-secondary mb-3">${escapeHtml(msg)}</p>
          <p class="text-2xs text-muted">Try animal ID 1 or browse the livestock registry.</p>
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
