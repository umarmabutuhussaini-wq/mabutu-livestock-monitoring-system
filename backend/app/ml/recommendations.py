"""Decision-support recommendations for model-estimated risk bands."""

RECOMMENDATION_POLICY_VERSION = "decision-support-v1.0"
DIAGNOSIS_DISCLAIMER = (
    "This is an ML-based risk signal for a recorded health event within the next seven days. "
    "It is not a veterinary diagnosis or treatment recommendation. Veterinary professionals "
    "remain responsible for clinical assessment."
)
ENGINEERING_BAND_NOTICE = "Engineering risk bands based on model probability; not veterinary clinical thresholds."


def recommendation_for(risk_level: str) -> tuple[str, str, str]:
    """Return title, severity, and safe decision-support guidance."""
    if risk_level == "low":
        return (
            "Low model-estimated risk",
            "info",
            "Continue routine monitoring and maintain normal observation schedules. Veterinary professionals remain responsible for clinical assessment.",
        )
    if risk_level == "medium":
        return (
            "Moderate model-estimated risk",
            "warning",
            "Consider reviewing the animal's recent activity history and health records more closely. Increased observation may be appropriate. Veterinary professionals remain responsible for clinical assessment.",
        )
    if risk_level == "high":
        return (
            "High model-estimated risk",
            "danger",
            "Consider prompt review of the animal's recent activity and health records and veterinary assessment if concerning signs are present. Veterinary professionals remain responsible for clinical assessment.",
        )
    raise ValueError("Unsupported model risk level")
