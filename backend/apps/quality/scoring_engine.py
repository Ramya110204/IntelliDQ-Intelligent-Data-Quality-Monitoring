"""
Reusable Data Quality Scoring Engine (Module 8).

Implements the configurable weighted formula:
    DQ Score = w_C * C + w_U * U + w_V * V + w_S * S + w_A * A

Default weights:
    C (Completeness) = 0.25
    U (Uniqueness)   = 0.20
    V (Validity)     = 0.20
    S (Consistency)  = 0.20
    A (Accuracy-related validation) = 0.15
"""

from dataclasses import dataclass
from typing import Dict, Optional

DEFAULT_WEIGHTS: Dict[str, float] = {
    "completeness": 0.25,
    "uniqueness": 0.20,
    "validity": 0.20,
    "consistency": 0.20,
    "accuracy": 0.15,
}

METHODOLOGY_LIMITATIONS_DOC = (
    "IntelliDQ computes the Overall Data Quality Score using the configurable weighted formula "
    "DQ = wC*C + wU*U + wV*V + wS*S + wA*A (default: 0.25C + 0.20U + 0.20V + 0.20S + 0.15A), "
    "with each dimension bounded in [0, 100]. "
    "IMPORTANT LIMITATION ON ACCURACY (A): Without an external authoritative ground-truth reference "
    "dataset, true real-world accuracy cannot be measured directly. Therefore, the 'A' dimension in "
    "this engine represents rule-based accuracy-related validation (domain plausibility bounds, "
    "Great Expectations assertions, statistical/IQR range conformance, and cross-rule checks). "
    "A high score indicates strong structural and rule conformance, not verified factual truth."
)


def clamp_score(value: float) -> float:
    """Clamp any numeric score strictly into [0.0, 100.0] and round to 2 decimals."""
    return round(max(0.0, min(100.0, float(value))), 2)


def normalize_and_validate_weights(weights: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    """Validate weights dictionary and ensure sum equals 1.0."""
    if not weights:
        return dict(DEFAULT_WEIGHTS)

    keys = ("completeness", "uniqueness", "validity", "consistency", "accuracy")
    parsed: Dict[str, float] = {}
    for k in keys:
        if k not in weights:
            raise ValueError(f"Missing weight key '{k}'.")
        v = float(weights[k])
        if v < 0.0 or v > 1.0:
            raise ValueError(f"Weight '{k}' must be between 0.0 and 1.0.")
        parsed[k] = round(v, 4)

    total = sum(parsed.values())
    if abs(total - 1.0) > 0.005:
        raise ValueError(f"Weights must sum to 1.0 (received sum={total:.4f}).")
    return parsed


@dataclass
class DimensionMetrics:
    completeness: float
    uniqueness: float
    validity: float
    consistency: float
    accuracy_validation: float


class DataQualityScoringEngine:
    """Reusable scoring engine computing dimensional and overall DQ scores."""

    def __init__(self, weights: Optional[Dict[str, float]] = None):
        self.weights = normalize_and_validate_weights(weights)

    def calculate(self, metrics: DimensionMetrics) -> Dict[str, object]:
        c = clamp_score(metrics.completeness)
        u = clamp_score(metrics.uniqueness)
        v = clamp_score(metrics.validity)
        s = clamp_score(metrics.consistency)
        a = clamp_score(metrics.accuracy_validation)

        overall = clamp_score(
            self.weights["completeness"] * c
            + self.weights["uniqueness"] * u
            + self.weights["validity"] * v
            + self.weights["consistency"] * s
            + self.weights["accuracy"] * a
        )

        return {
            "completeness_score": c,
            "uniqueness_score": u,
            "validity_score": v,
            "consistency_score": s,
            "accuracy_validation_score": a,
            "overall_dq_score": overall,
            "weights_used": dict(self.weights),
            "methodology_notes": METHODOLOGY_LIMITATIONS_DOC,
        }
