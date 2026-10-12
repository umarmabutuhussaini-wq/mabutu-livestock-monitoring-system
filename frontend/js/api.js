/**
 * Unified API Client for FastAPI backend endpoints.
 * Handles token attachment, request formatting, and explicit HTTP error propagation.
 */
import { CONFIG } from "./config.js";

class ApiClient {
  constructor() {
    this.token = sessionStorage.getItem("smartlivestock_jwt") || "";
  }

  setToken(token) {
    this.token = token || "";
    if (token) {
      sessionStorage.setItem("smartlivestock_jwt", token);
    } else {
      sessionStorage.removeItem("smartlivestock_jwt");
    }
  }

  getToken() {
    return this.token;
  }

  async request(endpoint, options = {}) {
    const url = endpoint.startsWith("http") ? endpoint : `${CONFIG.API_BASE}${endpoint}`;
    const headers = {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    };

    if (this.token) {
      headers["Authorization"] = `Bearer ${this.token}`;
    }

    try {
      const response = await fetch(url, {
        ...options,
        headers,
      });

      let data = null;
      const contentType = response.headers.get("content-type") || "";
      if (contentType.includes("application/json")) {
        data = await response.json();
      } else {
        data = await response.text();
      }

      if (!response.ok) {
        let errorMessage = `HTTP ${response.status}: ${response.statusText}`;
        if (data && typeof data === "object" && data.detail) {
          if (Array.isArray(data.detail)) {
            // Pydantic validation errors
            errorMessage = data.detail.map(d => `${d.loc ? d.loc.join('.') + ': ' : ''}${d.msg}`).join("; ");
          } else {
            errorMessage = String(data.detail);
          }
        }
        return {
          ok: false,
          status: response.status,
          error: errorMessage,
          data,
        };
      }

      return {
        ok: true,
        status: response.status,
        data,
      };
    } catch (err) {
      return {
        ok: false,
        status: 0,
        error: `Network Error: ${err.message || "Failed to reach backend server"}`,
        data: null,
      };
    }
  }

  // --- Auth endpoints ---
  login(identifier, password) {
    return this.request("/auth/login", {
      method: "POST",
      body: JSON.stringify({ identifier, password }),
    });
  }

  getMe() {
    return this.request("/auth/me");
  }

  getPermissions() {
    return this.request("/auth/permissions");
  }

  // --- Activity Ingestion & Observations ---
  ingestActivity(payload) {
    return this.request("/activity/ingest", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  getBatchStatus(batchId) {
    return this.request(`/activity/batches/${batchId}`);
  }

  listObservations(params = {}) {
    const query = new URLSearchParams();
    if (params.source_cow_id) query.set("source_cow_id", params.source_cow_id);
    if (params.observation_date) query.set("observation_date", params.observation_date);
    if (params.start_date) query.set("start_date", params.start_date);
    if (params.end_date) query.set("end_date", params.end_date);
    if (params.limit) query.set("limit", params.limit);
    if (params.offset) query.set("offset", params.offset);
    return this.request(`/activity/observations?${query.toString()}`);
  }

  // --- Feature Assembly ---
  getStoredFeatures(sourceCowId, targetDate, sourceSystem = "INRAE") {
    const query = new URLSearchParams({
      target_date: targetDate,
      source_system: sourceSystem,
    });
    return this.request(`/activity/features/${encodeURIComponent(sourceCowId)}?${query.toString()}`);
  }

  assembleAdHocFeatures(payload) {
    return this.request("/activity/features/assemble", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  // --- Health-Risk Prediction ---
  // Pipeline prediction from stored database observations (V1.0)
  predictStoredActivity(sourceCowId, targetDate, sourceSystem = "INRAE") {
    return this.request("/activity/features/predict", {
      method: "POST",
      body: JSON.stringify({
        source_cow_id: sourceCowId,
        target_date: targetDate,
        source_system: sourceSystem,
      }),
    });
  }

  // Direct V1.0 model prediction using 24-feature dictionary
  predictHealthRiskDirect(features) {
    return this.request("/ml/health-risk-predict", {
      method: "POST",
      body: JSON.stringify({ features }),
    });
  }

  // --- Alerts & Recommendations ---
  listAlerts(params = {}) {
    const query = new URLSearchParams();
    if (params.status) query.set("status", params.status);
    if (params.animal_id) query.set("animal_id", params.animal_id);
    if (params.model_version) query.set("model_version", params.model_version);
    if (params.date) query.set("date", params.date);
    if (params.page) query.set("page", params.page);
    if (params.page_size) query.set("page_size", params.page_size);
    return this.request(`/alerts?${query.toString()}`);
  }

  evaluateAlert(payload) {
    return this.request("/alerts/evaluate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  acknowledgeAlert(alertId) {
    return this.request(`/alerts/${alertId}/acknowledge`, {
      method: "POST",
    });
  }

  resolveAlert(alertId) {
    return this.request(`/alerts/${alertId}/resolve`, {
      method: "POST",
    });
  }

  dismissAlert(alertId) {
    return this.request(`/alerts/${alertId}/dismiss`, {
      method: "POST",
    });
  }

  // --- Livestock Registry ---
  listLivestock(params = {}) {
    const query = new URLSearchParams();
    if (params.page) query.set("page", params.page);
    if (params.page_size) query.set("page_size", params.page_size || 50);
    if (params.limit) query.set("page_size", params.limit);
    if (params.q) query.set("q", params.q);
    if (params.species) query.set("species", params.species);
    if (params.risk) query.set("risk", params.risk);
    return this.request(`/livestock?${query.toString()}`);
  }

  getAnimal(livestockId) {
    return this.request(`/livestock/${livestockId}`);
  }

  // --- Feature #1: Command Center ---
  getCommandCenter(farmId = null) {
    const query = farmId ? `?farm_id=${encodeURIComponent(farmId)}` : "";
    return this.request(`/monitoring/command-center${query}`);
  }

  // --- Feature #2: Animal Health Timeline & Individual Monitoring ---
  getAnimalTimeline(livestockId) {
    return this.request(`/animals/${encodeURIComponent(livestockId)}/timeline`);
  }

  getAnimalMonitoring(livestockId, params = {}) {
    const query = new URLSearchParams();
    if (params.reference_date) query.set("reference_date", params.reference_date);
    if (params.minimum_history_days) query.set("minimum_history_days", params.minimum_history_days);
    const qs = query.toString() ? `?${query.toString()}` : "";
    return this.request(`/animals/${encodeURIComponent(livestockId)}/monitoring${qs}`);
  }

  // --- Super Admin Control Center ---
  listUsers(params = {}) {
    const query = new URLSearchParams();
    if (params.limit) query.set("limit", params.limit);
    if (params.offset) query.set("offset", params.offset);
    if (params.role) query.set("role", params.role);
    return this.request(`/auth/users?${query.toString()}`);
  }

  createUser(payload) {
    return this.request("/auth/users", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  updateUserStatus(userId, payload) {
    return this.request(`/auth/users/${userId}/status`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  updatePermissions(permissions) {
    return this.request("/auth/permissions", {
      method: "PUT",
      body: JSON.stringify({ permissions }),
    });
  }

  listAuditLogs(params = {}) {
    const query = new URLSearchParams();
    if (params.limit) query.set("limit", params.limit);
    if (params.offset) query.set("offset", params.offset);
    return this.request(`/auth/audit-logs?${query.toString()}`);
  }

  getSystemStatus() {
    return this.request("/auth/system-status");
  }

  // --- Self-Service Password Recovery ---
  forgotPassword(email) {
    return this.request("/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    });
  }

  verifyOtp(email, otp_code) {
    return this.request("/auth/verify-otp", {
      method: "POST",
      body: JSON.stringify({ email, otp_code }),
    });
  }

  resetPassword(payload) {
    return this.request("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  // --- System Health ---
  getHealth() {
    return this.request("/health");
  }

  getReadiness() {
    return this.request("/health/ready");
  }
}

export const api = new ApiClient();
