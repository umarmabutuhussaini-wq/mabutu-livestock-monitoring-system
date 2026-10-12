/**
 * Livestock Registry Component:
 * Lists livestock animals, details, and allows one-click transition into
 * activity observation and feature inspection workflows.
 */
import { api } from "../api.js";

export async function renderLivestock(container) {
  container.innerHTML = `
    <div class="page-header">
      <div class="eyebrow"><span class="eyebrow-line"></span> LIVESTOCK REGISTRY</div>
      <h1 class="page-title">On-Farm Animals & Sensor Linkage</h1>
      <p class="page-lede">Manage monitored animals, inspect activity telemetry, and link local livestock entities to sensor observations.</p>
    </div>

    <div class="panel">
      <div class="panel-header">
        <h3>Livestock Registry</h3>
        <button class="btn-sm" id="btn-refresh-livestock">Refresh Animals</button>
      </div>
      <div class="panel-body" id="livestock-table-container">
        <div class="loading-spinner">Loading livestock animals...</div>
      </div>
    </div>
  `;

  document.getElementById("btn-refresh-livestock").addEventListener("click", () => {
    loadLivestock();
  });

  loadLivestock();
}

async function loadLivestock() {
  const container = document.getElementById("livestock-table-container");
  if (!container) return;

  container.innerHTML = `<div class="loading-spinner">Loading livestock animals...</div>`;

  const res = await api.listLivestock({ limit: 50 });
  if (!res.ok) {
    container.innerHTML = `<div class="empty-state text-rose">${res.error || "Failed to load livestock animals. Check login session."}</div>`;
    return;
  }

  const animals = res.data?.items || res.data || [];
  if (!Array.isArray(animals) || animals.length === 0) {
    container.innerHTML = `<div class="empty-state">No livestock animals registered in current farm scope.</div>`;
    return;
  }

  container.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>ID</th>
          <th>Tag Number</th>
          <th>Name</th>
          <th>Species</th>
          <th>Breed</th>
          <th>Status</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        ${animals.map(a => `
          <tr>
            <td class="font-mono text-muted">#${a.id}</td>
            <td><strong>${a.tag_number || a.ear_tag || "TAG-" + a.id}</strong></td>
            <td>${a.name || "—"}</td>
            <td>${a.species || "Cattle"}</td>
            <td>${a.breed || "Holstein"}</td>
            <td><span class="status-pill active">${a.status || "Active"}</span></td>
            <td>
              <button class="btn-sm btn-outline" onclick="window.inspectAnimalActivity('${a.tag_number || a.id}')">
                Inspect Activity →
              </button>
            </td>
          </tr>
        `).join('')}
      </tbody>
    </table>
  `;
}
