/**
 * Super Admin Control Center
 * Mission-critical administrative console with real backend user management,
 * permission matrix editing, live audit trail, and UI theme/appearance engine.
 * Strictly gated server-side to the `super_admin` role.
 */
import { api } from "../api.js";
import { auth } from "../auth.js";
import { CONFIG } from "../config.js";

export const ControlCenter = {
  container: null,
  activeSubTab: "system",

  async render(container) {
    this.container = container;

    if (!auth.hasRole("super_admin")) {
      container.innerHTML = `
        <div class="card p-6 text-center">
          <div class="text-danger text-2xl mb-2">⛔ Access Denied</div>
          <h2 class="text-base font-bold mb-2">Super Administrator Clearance Required</h2>
          <p class="text-xs text-secondary mb-4">
            The Control Center is restricted to system administrators with global authority.
          </p>
          <a href="#/dashboard" class="btn btn-primary btn-sm">Return to Dashboard</a>
        </div>
      `;
      return;
    }

    container.innerHTML = `
      <div class="page-header flex-between mb-4">
        <div>
          <h1 class="page-title">Super Admin Control Center</h1>
          <p class="text-sm text-secondary">
            Global system governance, multi-tenant user provisioning, security parameters, and audit logging.
          </p>
        </div>
        <div>
          <span class="badge badge-primary font-mono">ROLE: super_admin</span>
        </div>
      </div>

      <!-- Sub-Navigation Tabs -->
      <div class="sub-nav flex-row gap-2 border-b border-border pb-2 mb-4">
        <button class="sub-nav-btn active" data-sub="system">System Health</button>
        <button class="sub-nav-btn" data-sub="users">User Governance</button>
        <button class="sub-nav-btn" data-sub="permissions">Roles & Matrix</button>
        <button class="sub-nav-btn" data-sub="audit">Security & Audit</button>
        <button class="sub-nav-btn" data-sub="appearance">UI & Theme Engine</button>
      </div>

      <!-- Tab Content Area -->
      <div id="control-tab-content">
        <div class="loading-state text-sm text-secondary p-4">Loading control center subsystem...</div>
      </div>

      <!-- Create User Modal Container -->
      <div id="create-user-modal" class="modal-overlay hidden">
        <div class="modal-card">
          <div class="modal-header">
            <h3>Provision New User Account</h3>
            <button class="close-btn" id="btn-close-create-user">&times;</button>
          </div>
          <div class="modal-body">
            <form id="create-user-form" class="app-form">
              <div class="form-group mb-3">
                <label class="text-xs font-semibold">Full Name</label>
                <input type="text" id="cu-fullname" class="form-input" placeholder="e.g. Dr. Jane Doe" required />
              </div>
              <div class="grid grid-2 gap-3 mb-3">
                <div class="form-group">
                  <label class="text-xs font-semibold">Username</label>
                  <input type="text" id="cu-username" class="form-input" placeholder="janedoe" required />
                </div>
                <div class="form-group">
                  <label class="text-xs font-semibold">Email Address</label>
                  <input type="email" id="cu-email" class="form-input" placeholder="jane@farm.test" required />
                </div>
              </div>
              <div class="grid grid-2 gap-3 mb-3">
                <div class="form-group">
                  <label class="text-xs font-semibold">System Role</label>
                  <select id="cu-role" class="form-select" required>
                    <option value="farm_worker">Farm Worker</option>
                    <option value="veterinarian">Veterinarian</option>
                    <option value="farm_admin">Farm Administrator</option>
                    <option value="researcher">Researcher</option>
                    <option value="super_admin">Super Administrator</option>
                  </select>
                </div>
                <div class="form-group">
                  <label class="text-xs font-semibold">Assigned Farm ID</label>
                  <input type="number" id="cu-farmid" class="form-input" placeholder="1" min="1" />
                </div>
              </div>
              <div class="form-group mb-4">
                <label class="text-xs font-semibold">Initial Password</label>
                <input type="password" id="cu-password" class="form-input" placeholder="Min. 8 characters" minlength="8" required />
              </div>
              <div class="modal-actions flex-between">
                <button type="button" class="btn btn-secondary btn-sm" id="btn-cancel-create-user">Cancel</button>
                <button type="submit" class="btn btn-primary btn-sm">Provision Account</button>
              </div>
            </form>
          </div>
        </div>
      </div>
    `;

    this.bindSubNav();
    await this.renderSubTab("system");
  },

  bindSubNav() {
    const btns = this.container.querySelectorAll(".sub-nav-btn");
    btns.forEach(btn => {
      btn.addEventListener("click", () => {
        btns.forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        const sub = btn.dataset.sub;
        this.activeSubTab = sub;
        this.renderSubTab(sub);
      });
    });

    // Create User modal hooks
    const modal = document.getElementById("create-user-modal");
    const closeBtn = document.getElementById("btn-close-create-user");
    const cancelBtn = document.getElementById("btn-cancel-create-user");
    const form = document.getElementById("create-user-form");

    if (closeBtn) closeBtn.onclick = () => modal.classList.add("hidden");
    if (cancelBtn) cancelBtn.onclick = () => modal.classList.add("hidden");

    if (form) {
      form.onsubmit = async (e) => {
        e.preventDefault();
        const payload = {
          full_name: document.getElementById("cu-fullname").value.trim(),
          username: document.getElementById("cu-username").value.trim(),
          email: document.getElementById("cu-email").value.trim(),
          role: document.getElementById("cu-role").value,
          password: document.getElementById("cu-password").value,
          farm_id: document.getElementById("cu-farmid").value ? parseInt(document.getElementById("cu-farmid").value, 10) : null,
        };

        const res = await api.createUser(payload);
        if (res.ok) {
          modal.classList.add("hidden");
          form.reset();
          alert(`Account ${payload.username} successfully provisioned!`);
          this.renderSubTab("users");
        } else {
          alert(`Provisioning failed: ${res.error}`);
        }
      };
    }
  },

  async renderSubTab(sub) {
    const area = document.getElementById("control-tab-content");
    if (!area) return;

    if (sub === "system") {
      await this.renderSystemTab(area);
    } else if (sub === "users") {
      await this.renderUsersTab(area);
    } else if (sub === "permissions") {
      await this.renderPermissionsTab(area);
    } else if (sub === "audit") {
      await this.renderAuditTab(area);
    } else if (sub === "appearance") {
      this.renderAppearanceTab(area);
    }
  },

  // 1. System Health Tab
  async renderSystemTab(area) {
    area.innerHTML = `<div class="loading-state text-sm text-secondary p-4">Querying system runtime diagnostics...</div>`;
    try {
      const [statusRes, readyRes] = await Promise.all([
        api.getSystemStatus(),
        api.getReadiness()
      ]);

      const sys = statusRes.ok ? statusRes.data : { status: "unknown" };
      const ready = readyRes.ok ? readyRes.data : { status: "offline" };

      area.innerHTML = `
        <div class="grid grid-3 mb-4">
          <div class="card p-4">
            <div class="metric-label text-xs text-secondary">Backend API Service</div>
            <div class="metric-value font-mono text-success">ONLINE</div>
            <div class="text-xs text-secondary mt-1">Version: <strong>${sys.app_version || '0.1.0'}</strong> (FastAPI)</div>
          </div>
          <div class="card p-4">
            <div class="metric-label text-xs text-secondary">Database Connection</div>
            <div class="metric-value font-mono ${ready.database === 'connected' ? 'text-success' : 'text-danger'}">
              ${ready.database === 'connected' ? 'CONNECTED' : 'DISCONNECTED'}
            </div>
            <div class="text-xs text-secondary mt-1">Isolation: <strong>Multi-Tenant Enforced</strong></div>
          </div>
          <div class="card p-4">
            <div class="metric-label text-xs text-secondary">ML Inference Engine</div>
            <div class="metric-value font-mono text-primary">${ready.ml_model || 'AVAILABLE'}</div>
            <div class="text-xs text-secondary mt-1">Artifact: <strong>${sys.health_risk_model_version || 'V1.0'}</strong></div>
          </div>
        </div>

        <div class="card p-4 mb-4">
          <h3 class="card-title text-base font-semibold mb-3">Platform Inventory</h3>
          <div class="grid grid-3 gap-3 text-xs">
            <div class="p-3 bg-subtle rounded">
              <span class="text-secondary">Registered Users:</span>
              <div class="text-lg font-bold font-mono mt-1">${sys.total_users || 0}</div>
            </div>
            <div class="p-3 bg-subtle rounded">
              <span class="text-secondary">Active Approved Users:</span>
              <div class="text-lg font-bold font-mono text-success mt-1">${sys.active_users || 0}</div>
            </div>
            <div class="p-3 bg-subtle rounded">
              <span class="text-secondary">Tracked Livestock:</span>
              <div class="text-lg font-bold font-mono text-primary mt-1">${sys.total_animals || 0}</div>
            </div>
          </div>
        </div>
      `;
    } catch (err) {
      area.innerHTML = `<div class="card p-4 text-danger">Failed to retrieve system status: ${escapeHtml(err.message)}</div>`;
    }
  },

  // 2. User Administration Tab
  async renderUsersTab(area) {
    area.innerHTML = `<div class="loading-state text-sm text-secondary p-4">Querying user registry...</div>`;
    try {
      const res = await api.listUsers({ limit: 100 });
      if (!res.ok) {
        area.innerHTML = `<div class="card p-4 text-danger">${res.error}</div>`;
        return;
      }

      const users = res.data || [];

      area.innerHTML = `
        <div class="flex-between mb-3">
          <div>
            <h3 class="card-title text-base font-semibold">User Directory</h3>
            <span class="text-xs text-secondary">${users.length} registered accounts</span>
          </div>
          <button id="btn-open-create-user" class="btn btn-primary btn-sm">+ Provision User</button>
        </div>

        <div class="card p-0 table-responsive">
          <table class="data-table text-xs">
            <thead>
              <tr>
                <th>ID</th>
                <th>Full Name</th>
                <th>Username</th>
                <th>Email</th>
                <th>Role</th>
                <th>Farm ID</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              ${users.map(u => `
                <tr>
                  <td class="font-mono text-secondary">${u.id}</td>
                  <td class="font-semibold">${escapeHtml(u.full_name || '—')}</td>
                  <td class="font-mono">${escapeHtml(u.username)}</td>
                  <td>${escapeHtml(u.email)}</td>
                  <td><span class="badge ${u.role === 'super_admin' ? 'badge-primary' : (u.role === 'veterinarian' ? 'badge-info' : 'badge-subtle')}">${u.role}</span></td>
                  <td class="font-mono">${u.farm_id || 'Global'}</td>
                  <td>
                    <span class="badge ${u.is_active ? 'badge-success' : 'badge-danger'}">
                      ${u.is_active ? 'Active' : 'Deactivated'}
                    </span>
                  </td>
                  <td>
                    ${u.role !== 'super_admin' ? `
                      <button class="btn btn-xs ${u.is_active ? 'btn-outline-danger' : 'btn-outline-success'} btn-toggle-status" data-id="${u.id}" data-active="${u.is_active ? '0' : '1'}">
                        ${u.is_active ? 'Deactivate' : 'Reactivate'}
                      </button>
                    ` : '<span class="text-muted text-2xs italic">Protected</span>'}
                  </td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      `;

      document.getElementById("btn-open-create-user").onclick = () => {
        document.getElementById("create-user-modal").classList.remove("hidden");
      };

      area.querySelectorAll(".btn-toggle-status").forEach(btn => {
        btn.addEventListener("click", async () => {
          const id = btn.dataset.id;
          const newActive = btn.dataset.active === "1";
          btn.disabled = true;
          const patchRes = await api.updateUserStatus(id, { is_active: newActive });
          if (patchRes.ok) {
            this.renderUsersTab(area);
          } else {
            alert(`Failed to update status: ${patchRes.error}`);
            btn.disabled = false;
          }
        });
      });
    } catch (err) {
      area.innerHTML = `<div class="card p-4 text-danger">Error: ${escapeHtml(err.message)}</div>`;
    }
  },

  // 3. Roles & Permissions Tab
  async renderPermissionsTab(area) {
    area.innerHTML = `<div class="loading-state text-sm text-secondary p-4">Loading permission matrix...</div>`;
    try {
      const res = await api.getPermissions();
      if (!res.ok) {
        area.innerHTML = `<div class="card p-4 text-danger">${res.error}</div>`;
        return;
      }

      const permissions = res.data || [];
      const roles = ["farm_admin", "veterinarian", "farm_worker", "researcher"];
      const modules = ["livestock", "health", "activity", "alerts", "reports", "users"];

      area.innerHTML = `
        <div class="card p-4 mb-4">
          <div class="flex-between mb-3">
            <div>
              <h3 class="card-title text-base font-semibold">Role-Based Access Control Matrix</h3>
              <p class="text-xs text-secondary">
                Configure module-level view, create, edit, and delete authorities. Super Admin retains global override.
              </p>
            </div>
            <button id="btn-save-permissions" class="btn btn-primary btn-sm">Save Permissions Matrix</button>
          </div>

          <div class="table-responsive">
            <table class="data-table text-xs">
              <thead>
                <tr>
                  <th>Role</th>
                  <th>Module</th>
                  <th class="text-center">Can View</th>
                  <th class="text-center">Can Create</th>
                  <th class="text-center">Can Edit</th>
                  <th class="text-center">Can Delete</th>
                </tr>
              </thead>
              <tbody id="perm-matrix-tbody">
                ${roles.map(r => modules.map(m => {
                  const existing = permissions.find(p => p.role === r && p.module === m) || {};
                  return `
                    <tr data-role="${r}" data-module="${m}">
                      <td class="font-semibold">${r}</td>
                      <td class="font-mono">${m}</td>
                      <td class="text-center"><input type="checkbox" class="perm-view" ${existing.can_view ? 'checked' : ''} /></td>
                      <td class="text-center"><input type="checkbox" class="perm-create" ${existing.can_create ? 'checked' : ''} /></td>
                      <td class="text-center"><input type="checkbox" class="perm-edit" ${existing.can_edit ? 'checked' : ''} /></td>
                      <td class="text-center"><input type="checkbox" class="perm-delete" ${existing.can_delete ? 'checked' : ''} /></td>
                    </tr>
                  `;
                }).join('')).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;

      document.getElementById("btn-save-permissions").onclick = async () => {
        const rows = area.querySelectorAll("#perm-matrix-tbody tr");
        const updates = [];
        rows.forEach(r => {
          updates.push({
            role: r.dataset.role,
            module: r.dataset.module,
            can_view: r.querySelector(".perm-view").checked,
            can_create: r.querySelector(".perm-create").checked,
            can_edit: r.querySelector(".perm-edit").checked,
            can_delete: r.querySelector(".perm-delete").checked,
          });
        });

        const saveBtn = document.getElementById("btn-save-permissions");
        saveBtn.disabled = true;
        saveBtn.textContent = "Saving...";
        const updateRes = await api.updatePermissions(updates);
        if (updateRes.ok) {
          alert("Permissions matrix successfully updated and logged in audit trail!");
          this.renderPermissionsTab(area);
        } else {
          alert(`Update failed: ${updateRes.error}`);
          saveBtn.disabled = false;
          saveBtn.textContent = "Save Permissions Matrix";
        }
      };
    } catch (err) {
      area.innerHTML = `<div class="card p-4 text-danger">Error: ${escapeHtml(err.message)}</div>`;
    }
  },

  // 4. Audit Trail Tab
  async renderAuditTab(area) {
    area.innerHTML = `<div class="loading-state text-sm text-secondary p-4">Loading security audit records...</div>`;
    try {
      const res = await api.listAuditLogs({ limit: 50 });
      if (!res.ok) {
        area.innerHTML = `<div class="card p-4 text-danger">${res.error}</div>`;
        return;
      }

      const logs = res.data || [];

      area.innerHTML = `
        <div class="card p-4">
          <div class="card-header flex-between mb-3">
            <div>
              <h3 class="card-title text-base font-semibold">Security & Administrative Audit Trail</h3>
              <p class="text-xs text-secondary">Tamper-evident operational log tracking all privileged user and permission mutations.</p>
            </div>
            <span class="badge badge-info">${logs.length} Recent Entries</span>
          </div>

          <div class="table-responsive">
            <table class="data-table text-xs">
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Action</th>
                  <th>Entity</th>
                  <th>Actor ID</th>
                  <th>IP Address</th>
                </tr>
              </thead>
              <tbody>
                ${logs.map(l => `
                  <tr>
                    <td class="font-mono text-secondary">${l.created_at ? new Date(l.created_at).toLocaleString() : 'N/A'}</td>
                    <td class="font-mono font-semibold">${escapeHtml(l.action)}</td>
                    <td>${escapeHtml(l.entity_type || '—')}: ${l.entity_id || '—'}</td>
                    <td class="font-mono">${l.user_id || 'system'}</td>
                    <td class="font-mono text-secondary">${escapeHtml(l.ip_address || '127.0.0.1')}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } catch (err) {
      area.innerHTML = `<div class="card p-4 text-danger">Error loading audit logs: ${escapeHtml(err.message)}</div>`;
    }
  },

  // 5. UI & Theme Engine Tab
  renderAppearanceTab(area) {
    const currentTheme = localStorage.getItem("smartlivestock_theme") || "dark";
    const currentSpacing = localStorage.getItem("smartlivestock_spacing") || "comfortable";
    const currentMotion = localStorage.getItem("smartlivestock_motion") || "full";

    area.innerHTML = `
      <div class="card p-4 mb-4">
        <h3 class="card-title text-base font-semibold mb-2">Centralized Theme Engine</h3>
        <p class="text-xs text-secondary mb-4">
          Persist custom aesthetic design tokens in browser storage. Instant, CSS variable-driven runtime switching.
        </p>

        <div class="grid grid-2 gap-4">
          <!-- Color Themes -->
          <div class="form-group">
            <label class="text-xs font-semibold block mb-2">Color Palette Theme</label>
            <div class="flex-row gap-2">
              <button class="btn btn-sm btn-theme ${currentTheme === 'dark' ? 'btn-primary' : 'btn-secondary'}" data-theme="dark">Dark Observatory</button>
              <button class="btn btn-sm btn-theme ${currentTheme === 'light' ? 'btn-primary' : 'btn-secondary'}" data-theme="light">Clinical Light</button>
              <button class="btn btn-sm btn-theme ${currentTheme === 'blue' ? 'btn-primary' : 'btn-secondary'}" data-theme="blue">Deep Ocean</button>
              <button class="btn btn-sm btn-theme ${currentTheme === 'green' ? 'btn-primary' : 'btn-secondary'}" data-theme="green">Precision Pasture</button>
            </div>
          </div>

          <!-- UI Density -->
          <div class="form-group">
            <label class="text-xs font-semibold block mb-2">Interface Density</label>
            <div class="flex-row gap-2">
              <button class="btn btn-sm btn-density ${currentSpacing === 'compact' ? 'btn-primary' : 'btn-secondary'}" data-density="compact">Compact</button>
              <button class="btn btn-sm btn-density ${currentSpacing === 'comfortable' ? 'btn-primary' : 'btn-secondary'}" data-density="comfortable">Comfortable</button>
            </div>
          </div>

          <!-- Animation Control -->
          <div class="form-group">
            <label class="text-xs font-semibold block mb-2">Motion & Physics</label>
            <div class="flex-row gap-2">
              <button class="btn btn-sm btn-motion ${currentMotion === 'full' ? 'btn-primary' : 'btn-secondary'}" data-motion="full">Full Physics</button>
              <button class="btn btn-sm btn-motion ${currentMotion === 'reduced' ? 'btn-primary' : 'btn-secondary'}" data-motion="reduced">Reduced Motion</button>
              <button class="btn btn-sm btn-motion ${currentMotion === 'off' ? 'btn-primary' : 'btn-secondary'}" data-motion="off">Off</button>
            </div>
          </div>
        </div>
      </div>
    `;

    // Bind Theme Switchers
    area.querySelectorAll(".btn-theme").forEach(b => {
      b.onclick = () => {
        const theme = b.dataset.theme;
        document.documentElement.setAttribute("data-theme", theme);
        localStorage.setItem("smartlivestock_theme", theme);
        this.renderAppearanceTab(area);
      };
    });

    // Bind Density Switchers
    area.querySelectorAll(".btn-density").forEach(b => {
      b.onclick = () => {
        const density = b.dataset.density;
        document.documentElement.setAttribute("data-density", density);
        localStorage.setItem("smartlivestock_spacing", density);
        this.renderAppearanceTab(area);
      };
    });

    // Bind Motion Switchers
    area.querySelectorAll(".btn-motion").forEach(b => {
      b.onclick = () => {
        const motion = b.dataset.motion;
        document.documentElement.setAttribute("data-motion", motion);
        localStorage.setItem("smartlivestock_motion", motion);
        this.renderAppearanceTab(area);
      };
    });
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
