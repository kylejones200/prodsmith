"""Combine rule checks into workflow readiness scores and recommendations."""

from __future__ import annotations

from dataclasses import dataclass, field

from prodsmith.config import MIN_MONTHS_DECLINE, MIN_MONTHS_TYPE_CURVE
from prodsmith.history import ProductionHistory
from prodsmith.priors import BasinPriors
from prodsmith.rules import (
    Flag,
    check_allocation_artifact,
    check_analog_outlier,
    check_duplicate_months,
    check_first_prod_before_completion,
    check_impossible_rates,
    check_missing_months,
    check_negative_volumes,
    check_phase_swap,
    check_reporting_source_change,
    check_shut_in_recovery,
)

_TIER_THRESHOLDS = (
    (80, "High"),
    (50, "Moderate"),
)

_WORKFLOWS = (
    "basic_production_viewing",
    "type_curve_fitting",
    "decline_forecasting",
    "aries_economics",
    "analog_analytics",
)

_WORKFLOW_PENALTIES: dict[str, int] = {
    "negative_volume": 25,
    "duplicate_month": 30,
    "missing_months": 10,
    "first_prod_before_completion": 35,
    "impossible_rate": 30,
    "analog_outlier": 20,
    "phase_swap": 35,
    "reporting_source_change": 20,
    "allocation_artifact": 15,
    "shut_in_recovery": 10,
}


@dataclass
class WorkflowReadiness:
    """Readiness score for a specific downstream workflow."""

    workflow: str
    score: int
    ready: bool


@dataclass
class Report:
    """Result of running ProdSmith against a production history."""

    api_number: str
    score: int
    tier: str
    flags: list[Flag]
    readiness: list[WorkflowReadiness] = field(default_factory=list)
    recommendation: str = ""


def _tier(score: int) -> str:
    for threshold, name in _TIER_THRESHOLDS:
        if score >= threshold:
            return name
    return "Low"


def _workflow_score(workflow: str, flags: list[Flag], history: ProductionHistory) -> int:
    score = 100
    for flag in flags:
        if workflow in flag.workflow_impact:
            score -= _WORKFLOW_PENALTIES.get(flag.code, flag.penalty)

    if workflow == "type_curve_fitting":
        if history.n_months < MIN_MONTHS_TYPE_CURVE:
            score -= 35
        severe_blockers = {"phase_swap", "first_prod_before_completion", "duplicate_month"}
        if {f.code for f in flags} & severe_blockers:
            score -= 25

    if workflow == "decline_forecasting":
        if history.n_months < MIN_MONTHS_DECLINE:
            score -= 25
        if any(f.code in {"reporting_source_change", "allocation_artifact"} for f in flags):
            score -= 15

    if workflow == "aries_economics":
        if any(f.code in {"phase_swap", "analog_outlier", "first_prod_before_completion"} for f in flags):
            score -= 20

    return max(0, min(100, score))


def _recommendation(flags: list[Flag], readiness: list[WorkflowReadiness]) -> str:
    codes = {f.code for f in flags}
    type_curve = next((r for r in readiness if r.workflow == "type_curve_fitting"), None)

    if type_curve and not type_curve.ready:
        return "This well is not ready for type-curve fitting."
    if "phase_swap" in codes:
        return "Reconcile phase mapping before using this history in forecasting or economics."
    if "first_prod_before_completion" in codes:
        return "Fix lifecycle dates before tying production to completion or Aries start dates."
    if "analog_outlier" in codes:
        return "Verify reported volumes against state regulatory filings before analog or type-curve use."
    if "reporting_source_change" in codes:
        return (
            "Normalize reporting sources or truncate history at the source boundary "
            "before decline analysis."
        )
    if "missing_months" in codes or "duplicate_month" in codes:
        return "Repair the monthly production timeline before any rate-based workflow."
    if "negative_volume" in codes:
        return "Correct negative volumes before using this history in reserves or economics."
    return "Production history appears suitable for downstream forecasting and economics workflows."


def evaluate(history: ProductionHistory, priors: BasinPriors | None = None) -> Report:
    """Run all production QA checks and produce a workflow readiness report."""
    priors = priors or BasinPriors.load()

    flags: list[Flag] = []
    flags += check_negative_volumes(history)
    flags += check_duplicate_months(history)
    flags += check_missing_months(history)
    flags += check_first_prod_before_completion(history)
    flags += check_impossible_rates(history, priors)
    flags += check_analog_outlier(history, priors)
    flags += check_phase_swap(history, priors)
    flags += check_reporting_source_change(history)
    flags += check_allocation_artifact(history)
    flags += check_shut_in_recovery(history)

    score = max(0, 100 - sum(f.penalty for f in flags))
    readiness = [
        WorkflowReadiness(
            workflow=wf,
            score=_workflow_score(wf, flags, history),
            ready=_workflow_score(wf, flags, history) >= 70,
        )
        for wf in _WORKFLOWS
    ]
    return Report(
        api_number=history.api_number,
        score=score,
        tier=_tier(score),
        flags=flags,
        readiness=readiness,
        recommendation=_recommendation(flags, readiness),
    )
