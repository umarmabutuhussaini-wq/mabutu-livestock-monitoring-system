/**
 * Authentication and Role-Based Access Control State for SmartLivestock.
 * Conforms to the verified 5 backend roles:
 * - super_admin
 * - farm_admin
 * - veterinarian
 * - farm_worker
 * - researcher
 */
import { api } from "./api.js";
import { CONFIG } from "./config.js";

class AuthManager {
  constructor() {
    this.user = null;
    this.permissions = [];
    this.listeners = [];
  }

  onChange(callback) {
    this.listeners.push(callback);
  }

  notify() {
    for (const listener of this.listeners) {
      try {
        listener(this.user, this.permissions);
      } catch (err) {
        console.error("Auth listener error:", err);
      }
    }
  }

  isAuthenticated() {
    return Boolean(this.user && api.getToken());
  }

  getUser() {
    return this.user;
  }

  getRole() {
    return this.user?.role || "anonymous";
  }

  getCanonicalRoles() {
    return CONFIG.CANONICAL_ROLES;
  }

  hasRole(...roles) {
    if (!this.user) return false;
    if (this.user.role === "super_admin") return true;
    return roles.includes(this.user.role);
  }

  hasPermission(module, action = "can_view") {
    if (!this.user) return false;
    if (this.user.role === "super_admin") return true;
    const perm = this.permissions.find(p => p.module === module);
    if (!perm) return false;
    return Boolean(perm[action]);
  }

  async init() {
    const token = api.getToken();
    if (!token) {
      this.user = null;
      this.permissions = [];
      this.notify();
      return false;
    }

    const meRes = await api.getMe();
    if (meRes.ok) {
      this.user = meRes.data;
      const permRes = await api.getPermissions();
      if (permRes.ok && Array.isArray(permRes.data)) {
        this.permissions = permRes.data;
      }
      this.notify();
      return true;
    } else {
      // Invalid or expired token
      this.logout();
      return false;
    }
  }

  async login(identifier, password) {
    const res = await api.login(identifier, password);
    if (!res.ok) {
      return { success: false, error: res.error };
    }

    api.setToken(res.data.access_token);
    await this.init();
    return { success: true, user: this.user };
  }

  logout() {
    api.setToken("");
    this.user = null;
    this.permissions = [];
    this.notify();
  }
}

export const auth = new AuthManager();
