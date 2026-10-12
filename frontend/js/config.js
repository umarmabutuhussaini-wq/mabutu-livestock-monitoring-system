/**
 * Application Configuration for the SmartLivestock Frontend.
 * Production Model: health-risk-model-inrae-v1.0 (IMMUTABLE BASELINE)
 * Source Dataset: Data INRAE 10.15454/52J8YS
 */
export const CONFIG = {
  API_BASE: window.location.origin.includes("http") ? window.location.origin : "http://127.0.0.1:8000",
  PRODUCTION_MODEL_VERSION: "health-risk-model-inrae-v1.0",
  CANDIDATE_MODEL_VERSION: "health-risk-model-inrae-v1.1 (Candidate - Not Active)",
  SOURCE_SYSTEM_DEFAULT: "INRAE_52J8YS",
  SOURCE_DATASET_VERSION: "1.1",
  SOURCE_DOI: "10.15454/52J8YS",
  
  // Canonical Backend Roles (enum from database User model)
  ROLES: {
    SUPER_ADMIN: "super_admin",
    FARM_ADMIN: "farm_admin",
    VETERINARIAN: "veterinarian",
    FARM_WORKER: "farm_worker",
    RESEARCHER: "researcher",
  },

  CANONICAL_ROLES: [
    "super_admin",
    "farm_admin",
    "veterinarian",
    "farm_worker",
    "researcher",
  ],

  // Engineering risk bands (decision-support, NOT clinical diagnosis)
  // Backend Contract: LOW < 0.33, MEDIUM: 0.33 <= p < 0.66, HIGH >= 0.66
  RISK_THRESHOLDS: {
    LOW_UPPER: 0.33,
    HIGH_LOWER: 0.66,
  },

  classifyRiskLevel(probability) {
    if (probability === null || probability === undefined || isNaN(probability)) return "unknown";
    if (probability < this.RISK_THRESHOLDS.LOW_UPPER) return "low";
    if (probability < this.RISK_THRESHOLDS.HIGH_LOWER) return "medium";
    return "high";
  },

  CANONICAL_24_FEATURES: [
    "IN_ALLEYS",
    "REST",
    "EAT",
    "ACTIVITY_LEVEL",
    "observed_hours",
    "in_alleys_change",
    "in_alleys_prior_mean_7d",
    "in_alleys_deviation_7d",
    "in_alleys_prior_std_7d",
    "rest_change",
    "rest_prior_mean_7d",
    "rest_deviation_7d",
    "rest_prior_std_7d",
    "eat_change",
    "eat_prior_mean_7d",
    "eat_deviation_7d",
    "eat_prior_std_7d",
    "activity_level_change",
    "activity_level_prior_mean_7d",
    "activity_level_deviation_7d",
    "activity_level_prior_std_7d",
    "day_of_week",
    "month",
    "has_full_day",
  ],

  DECISION_SUPPORT_DISCLAIMER:
    "This is an ML-based risk signal for a recorded health event within the next seven days. It is not a veterinary diagnosis or treatment recommendation. Veterinary professionals remain responsible for clinical assessment.",
};
