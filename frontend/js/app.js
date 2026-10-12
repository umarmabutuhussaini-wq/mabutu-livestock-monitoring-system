/**
 * Main Application Orchestrator for SmartLivestock Frontend.
 * Provides production authentication flow, theme engine, interactive telemetry canvas,
 * and comprehensive multi-module navigation.
 */
import { api } from "./api.js";
import { auth } from "./auth.js";
import { renderDashboard } from "./components/dashboard.js";
import { renderIngestion } from "./components/ingestion.js";
import { renderFeatures } from "./components/features.js";
import { renderPrediction } from "./components/prediction.js";
import { renderAlerts } from "./components/alerts.js";
import { renderLivestock } from "./components/livestock.js";
import { CommandCenter } from "./components/command_center.js";
import { ControlCenter } from "./components/control_center.js";
import { AnimalMonitoring } from "./components/animal_monitoring.js";
import { ModelTransparency } from "./components/model_transparency.js";

// Global toast notification helper
window.showToast = function (message, type = "info") {
  const container = document.getElementById("toast-container");
  if (!container) return;

  const toast = document.createElement("div");
  toast.className = `toast-item toast-${type}`;
  toast.innerHTML = `
    <span class="toast-icon">${type === "success" ? "✓" : type === "error" ? "✕" : "ℹ"}</span>
    <span class="toast-msg">${message}</span>
  `;

  container.appendChild(toast);
  setTimeout(() => {
    toast.classList.add("fade-out");
    setTimeout(() => toast.remove(), 300);
  }, 3500);
};

// Global cross-navigation helpers
window.navigateToTab = function (tabName) {
  const btn = document.querySelector(`.nav-item[data-tab="${tabName}"]`);
  if (btn) btn.click();
};

window.inspectAnimalActivity = function (cowId) {
  window.navigateToTab("ingestion");
  setTimeout(() => {
    const input = document.getElementById("ingest-cow-id");
    const filterInput = document.getElementById("filter-cow-id");
    if (input) input.value = cowId;
    if (filterInput) {
      filterInput.value = cowId;
      document.getElementById("btn-refresh-obs")?.click();
    }
  }, 100);
};

window.inspectAnimalTimeline = function (animalId) {
  window.navigateToTab("animal_timeline");
  setTimeout(() => {
    const input = document.getElementById("mon-animal-id-input") || document.getElementById("timeline-animal-id-input");
    if (input) {
      input.value = animalId;
      const btn = document.getElementById("btn-load-monitoring") || document.getElementById("btn-load-timeline");
      btn?.click();
    }
  }, 100);
};

class Application {
  constructor() {
    this.activeTab = "command_center";
    this.resetToken = null;
    this.resetEmail = null;
  }

  async start() {
    this.initThemeEngine();
    this.initTelemetryCanvas();
    this.bindGlobalEvents();
    this.setupAuthUI();
    this.setupPasswordRecoveryUI();

    // Check if authenticated from persistent session
    await auth.init();

    // Render initial executive tab
    this.switchTab("command_center");
  }

  // --- Theme Engine ---
  initThemeEngine() {
    const savedTheme = localStorage.getItem("smartlivestock_theme") || "dark";
    document.documentElement.setAttribute("data-theme", savedTheme);

    const selector = document.getElementById("theme-selector");
    if (selector) {
      selector.value = savedTheme;
      selector.addEventListener("change", (e) => {
        const theme = e.target.value;
        document.documentElement.setAttribute("data-theme", theme);
        localStorage.setItem("smartlivestock_theme", theme);
        window.showToast(`Active Theme: ${theme.toUpperCase()}`, "info");
      });
    }
  }

  // --- 3D / Telemetry Canvas Particle Field ---
  initTelemetryCanvas() {
    const canvas = document.getElementById("telemetry-canvas");
    if (!canvas) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let width = (canvas.width = window.innerWidth);
    let height = (canvas.height = window.innerHeight);

    window.addEventListener("resize", () => {
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
    });

    const particles = [];
    const count = Math.min(45, Math.floor((width * height) / 35000));

    let mouseX = 0;
    let mouseY = 0;
    window.addEventListener("mousemove", (e) => {
      mouseX = (e.clientX / width - 0.5);
      mouseY = (e.clientY / height - 0.5);
    });

    for (let i = 0; i < count; i++) {
      particles.push({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.45,
        vy: (Math.random() - 0.5) * 0.45,
        z: Math.random() * 1.5 + 0.5, // 3D depth factor
        radius: Math.random() * 1.8 + 1,
      });
    }

    let animationId = null;

    const renderFrame = () => {
      // Respect prefers-reduced-motion
      if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
        return;
      }

      ctx.clearRect(0, 0, width, height);

      // Compute visual positions with 3D parallax offset
      const rendered = particles.map(p => ({
        x: p.x + mouseX * 24 * p.z,
        y: p.y + mouseY * 24 * p.z,
        z: p.z,
        radius: p.radius * (0.8 + p.z * 0.3),
        p: p
      }));

      // Draw connecting telemetry lines between adjacent nodes
      for (let i = 0; i < rendered.length; i++) {
        for (let j = i + 1; j < rendered.length; j++) {
          const dx = rendered[i].x - rendered[j].x;
          const dy = rendered[i].y - rendered[j].y;
          const dist = Math.sqrt(dx * dx + dy * dy);

          if (dist < 130) {
            const alpha = (1 - dist / 130) * 0.18 * Math.min(rendered[i].z, rendered[j].z);
            ctx.strokeStyle = `rgba(184, 242, 133, ${alpha})`;
            ctx.lineWidth = 0.75;
            ctx.beginPath();
            ctx.moveTo(rendered[i].x, rendered[i].y);
            ctx.lineTo(rendered[j].x, rendered[j].y);
            ctx.stroke();
          }
        }
      }

      // Draw particle nodes with depth sizing
      for (const r of rendered) {
        r.p.x += r.p.vx;
        r.p.y += r.p.vy;

        if (r.p.x < 0 || r.p.x > width) r.p.vx *= -1;
        if (r.p.y < 0 || r.p.y > height) r.p.vy *= -1;

        ctx.fillStyle = `rgba(184, 242, 133, ${0.25 + r.z * 0.25})`;
        ctx.beginPath();
        ctx.arc(r.x, r.y, r.radius, 0, Math.PI * 2);
        ctx.fill();
      }

      animationId = requestAnimationFrame(renderFrame);
    };

    renderFrame();
  }

  // --- Production Authentication UI ---
  setupAuthUI() {
    const loginModal = document.getElementById("login-modal");
    const loginBtn = document.getElementById("btn-header-login");
    const logoutBtn = document.getElementById("btn-header-logout");
    const closeLogin = document.getElementById("btn-close-login");
    const loginForm = document.getElementById("login-form");
    const togglePwBtn = document.getElementById("btn-toggle-pw");
    const pwInput = document.getElementById("login-pw");
    const errorBanner = document.getElementById("login-error-banner");
    const errorText = document.getElementById("login-error-text");
    const submitBtn = document.getElementById("btn-submit-login");
    const submitText = document.getElementById("login-btn-text");

    // Sync UI with Auth State
    auth.onChange((user) => {
      const userBadge = document.getElementById("auth-user-badge");
      const controlNavItem = document.getElementById("nav-control-center");

      if (user) {
        userBadge.classList.remove("hidden");
        userBadge.innerHTML = `
          <span class="user-avatar">👤</span>
          <span class="user-name"><strong>${user.username}</strong></span>
          <span class="role-pill">${user.role}</span>
        `;
        loginBtn.classList.add("hidden");
        logoutBtn.classList.remove("hidden");

        if (controlNavItem) {
          controlNavItem.style.opacity = "1";
        }
      } else {
        userBadge.classList.add("hidden");
        userBadge.innerHTML = "";
        loginBtn.classList.remove("hidden");
        logoutBtn.classList.add("hidden");

        if (controlNavItem) {
          controlNavItem.style.opacity = "0.7";
        }
      }
    });

    loginBtn.addEventListener("click", () => {
      if (errorBanner) errorBanner.classList.add("hidden");
      loginModal.classList.remove("hidden");
      document.getElementById("login-id")?.focus();
    });

    closeLogin.addEventListener("click", () => {
      loginModal.classList.add("hidden");
    });

    logoutBtn.addEventListener("click", () => {
      auth.logout();
      window.showToast("Signed out successfully.", "info");
      this.switchTab(this.activeTab);
    });

    // Show/Hide Password Toggle
    if (togglePwBtn && pwInput) {
      togglePwBtn.addEventListener("click", () => {
        const isPw = pwInput.type === "password";
        pwInput.type = isPw ? "text" : "password";
        togglePwBtn.textContent = isPw ? "🙈" : "👁️";
      });
    }

    // Submit Real Login
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const identifier = document.getElementById("login-id").value.trim();
      const password = pwInput.value;
      const remember = document.getElementById("login-remember")?.checked;

      if (!identifier || !password) return;

      submitBtn.disabled = true;
      submitText.textContent = "Verifying Credentials...";
      if (errorBanner) errorBanner.classList.add("hidden");

      try {
        const res = await auth.login(identifier, password);
        if (res.success) {
          loginModal.classList.add("hidden");
          loginForm.reset();
          window.showToast(`Authenticated as ${res.user.username} (${res.user.role})`, "success");
          this.switchTab(this.activeTab);
        } else {
          if (errorBanner && errorText) {
            errorText.textContent = res.error || "Authentication failed. Check your username and password.";
            errorBanner.classList.remove("hidden");
          }
        }
      } catch (err) {
        if (errorBanner && errorText) {
          errorText.textContent = `Error: ${err.message || "Failed to reach server"}`;
          errorBanner.classList.remove("hidden");
        }
      } finally {
        submitBtn.disabled = false;
        submitText.textContent = "Authenticate & Sign In";
      }
    });
  }

  // --- Self-Service Password Recovery (Forgot / OTP / Reset) ---
  setupPasswordRecoveryUI() {
    const forgotModal = document.getElementById("forgot-modal");
    const openForgotBtn = document.getElementById("btn-open-forgot");
    const closeForgotBtn = document.getElementById("btn-close-forgot");
    const loginModal = document.getElementById("login-modal");

    const step1 = document.getElementById("forgot-step-1");
    const step2 = document.getElementById("forgot-step-2");
    const step3 = document.getElementById("forgot-step-3");

    const statusBanner = document.getElementById("forgot-status-banner");
    const statusText = document.getElementById("forgot-status-text");

    const sendOtpBtn = document.getElementById("btn-send-otp");
    const verifyOtpBtn = document.getElementById("btn-verify-otp");
    const resetPwBtn = document.getElementById("btn-submit-reset");

    const showStatus = (msg, isError = false) => {
      if (statusBanner && statusText) {
        statusText.textContent = msg;
        statusBanner.style.color = isError ? "var(--rose)" : "var(--mint)";
        statusBanner.style.borderColor = isError ? "rgba(255, 156, 145, 0.4)" : "rgba(184, 242, 133, 0.4)";
        statusBanner.classList.remove("hidden");
      }
    };

    if (openForgotBtn) {
      openForgotBtn.addEventListener("click", () => {
        loginModal.classList.add("hidden");
        forgotModal.classList.remove("hidden");
        step1.classList.remove("hidden");
        step2.classList.add("hidden");
        step3.classList.add("hidden");
        if (statusBanner) statusBanner.classList.add("hidden");
      });
    }

    if (closeForgotBtn) {
      closeForgotBtn.addEventListener("click", () => {
        forgotModal.classList.add("hidden");
      });
    }

    // Step 1: Send OTP
    if (sendOtpBtn) {
      sendOtpBtn.addEventListener("click", async () => {
        const email = document.getElementById("forgot-email").value.trim();
        if (!email) {
          showStatus("Please enter your account email address.", true);
          return;
        }

        sendOtpBtn.disabled = true;
        sendOtpBtn.textContent = "Requesting Code...";
        try {
          const res = await api.forgotPassword(email);
          if (res.ok) {
            this.resetEmail = email;
            step1.classList.add("hidden");
            step2.classList.remove("hidden");
            showStatus("Verification code dispatched. Check your mailbox.");
          } else {
            showStatus(res.error || "Failed to dispatch recovery code.", true);
          }
        } catch (err) {
          showStatus(`Error: ${err.message}`, true);
        } finally {
          sendOtpBtn.disabled = false;
          sendOtpBtn.textContent = "Send Verification Code";
        }
      });
    }

    // Step 2: Verify OTP
    if (verifyOtpBtn) {
      verifyOtpBtn.addEventListener("click", async () => {
        const otp = document.getElementById("forgot-otp").value.trim();
        if (!otp || otp.length < 6) {
          showStatus("Enter the 6-digit OTP code received.", true);
          return;
        }

        verifyOtpBtn.disabled = true;
        verifyOtpBtn.textContent = "Validating Code...";
        try {
          const res = await api.verifyOtp(this.resetEmail, otp);
          if (res.ok && res.data?.reset_token) {
            this.resetToken = res.data.reset_token;
            step2.classList.add("hidden");
            step3.classList.remove("hidden");
            showStatus("Code verified. Please specify a new password.");
          } else {
            showStatus(res.error || "Invalid or expired passcode.", true);
          }
        } catch (err) {
          showStatus(`Error: ${err.message}`, true);
        } finally {
          verifyOtpBtn.disabled = false;
          verifyOtpBtn.textContent = "Verify Code";
        }
      });
    }

    // Step 3: Reset Password
    if (resetPwBtn) {
      resetPwBtn.addEventListener("click", async () => {
        const p1 = document.getElementById("forgot-new-pw").value;
        const p2 = document.getElementById("forgot-confirm-pw").value;

        if (!p1 || p1.length < 8) {
          showStatus("Password must be at least 8 characters.", true);
          return;
        }
        if (p1 !== p2) {
          showStatus("Passwords do not match.", true);
          return;
        }

        resetPwBtn.disabled = true;
        resetPwBtn.textContent = "Updating Password...";
        try {
          const res = await api.resetPassword({
            email: this.resetEmail,
            reset_token: this.resetToken,
            new_password: p1,
          });

          if (res.ok) {
            forgotModal.classList.add("hidden");
            window.showToast("Password updated successfully. Please sign in.", "success");
            loginModal.classList.remove("hidden");
          } else {
            showStatus(res.error || "Failed to update password.", true);
          }
        } catch (err) {
          showStatus(`Error: ${err.message}`, true);
        } finally {
          resetPwBtn.disabled = false;
          resetPwBtn.textContent = "Update Password & Return to Login";
        }
      });
    }
  }

  // --- Navigation & Tab Orchestration ---
  bindGlobalEvents() {
    document.querySelectorAll(".nav-item").forEach((item) => {
      item.addEventListener("click", () => {
        const tab = item.getAttribute("data-tab");
        this.switchTab(tab);
      });
    });

    const toggle = document.getElementById("btn-mobile-menu");
    const sidebar = document.querySelector(".sidebar");
    if (toggle && sidebar) {
      toggle.addEventListener("click", () => {
        sidebar.classList.toggle("open");
      });
    }
  }

  switchTab(tabName) {
    this.activeTab = tabName;

    // Update active nav styling
    document.querySelectorAll(".nav-item").forEach((btn) => {
      if (btn.getAttribute("data-tab") === tabName) {
        btn.classList.add("active");
      } else {
        btn.classList.remove("active");
      }
    });

    // Update breadcrumb title
    const crumb = document.getElementById("crumb-current");
    if (crumb) {
      const titles = {
        command_center: "COMMAND CENTER",
        dashboard: "HERD OVERVIEW",
        animal_timeline: "ANIMAL TIMELINE",
        ingestion: "ACTIVITY INGESTION",
        features: "24-FEATURE ASSEMBLY",
        prediction: "V1.0 HEALTH RISK",
        alerts: "ALERTS & ACTIONS",
        livestock: "LIVESTOCK REGISTRY",
        model_intelligence: "MODEL INTELLIGENCE",
        control_center: "SUPER ADMIN CONTROL CENTER",
      };
      crumb.textContent = titles[tabName] || tabName.toUpperCase();
    }

    // Close mobile menu if open
    document.querySelector(".sidebar")?.classList.remove("open");

    const mainContainer = document.getElementById("app-main-content");
    if (!mainContainer) return;

    mainContainer.innerHTML = "";

    switch (tabName) {
      case "command_center":
        CommandCenter.render(mainContainer);
        break;
      case "dashboard":
        renderDashboard(mainContainer);
        break;
      case "animal_timeline":
      case "animal_monitoring":
        AnimalMonitoring.render(mainContainer);
        break;
      case "ingestion":
        renderIngestion(mainContainer);
        break;
      case "features":
        renderFeatures(mainContainer);
        break;
      case "prediction":
        renderPrediction(mainContainer);
        break;
      case "alerts":
        renderAlerts(mainContainer);
        break;
      case "livestock":
        renderLivestock(mainContainer);
        break;
      case "model_intelligence":
        ModelTransparency.render(mainContainer);
        break;
      case "control_center":
        ControlCenter.render(mainContainer);
        break;
      default:
        CommandCenter.render(mainContainer);
    }
  }
}

// Bootstrap application on DOM ready
document.addEventListener("DOMContentLoaded", () => {
  const app = new Application();
  app.start();
});
