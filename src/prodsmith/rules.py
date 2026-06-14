"""Rule-based production QA checks for monthly production histories."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from statistics import median

from prodsmith.config import (
    ANALOG_OUTLIER_MULTIPLIER,
    DATE_FORMAT,
    MIN_STABLE_MONTHS_POST_CLEANUP,
    PHASE_SWAP_MIN_MONTHS,
    RATE_SPIKE_MULTIPLIER,
    REPORTING_CHANGE_THRESHOLD,
)
from prodsmith.history import ProductionHistory
from prodsmith.priors import BasinPriors


@dataclass
class Flag:
    """A single production-data issue found by a rule check."""

    code: str
    severity: str  # "moderate" or "severe"
    message: str
    penalty: int
    workflow_impact: list[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.workflow_impact is None:
            self.workflow_impact = []


def _month_key(date_str: str) -> tuple[int, int]:
    dt = datetime.strptime(date_str, DATE_FORMAT)
    return dt.year, dt.month


def _next_month(year: int, month: int) -> tuple[int, int]:
    if month == 12:
        return year + 1, 1
    return year, month + 1


def check_negative_volumes(history: ProductionHistory) -> list[Flag]:
    """Flag negative oil, gas, or water volumes."""
    flags = []
    for rec in history.sorted_records:
        for phase, value in (("oil", rec.oil_bbl), ("gas", rec.gas_mcf), ("water", rec.water_bbl)):
            if value is not None and value < 0:
                flags.append(
                    Flag(
                        code="negative_volume",
                        severity="severe",
                        message=(
                            f"Negative {phase} volume ({value:,.0f}) reported for {rec.production_date}."
                        ),
                        penalty=15,
                        workflow_impact=["type_curve_fitting", "decline_forecasting", "aries_economics"],
                    )
                )
    return flags


def check_duplicate_months(history: ProductionHistory) -> list[Flag]:
    """Flag duplicate production months in the same history."""
    seen: dict[str, int] = {}
    flags = []
    for rec in history.sorted_records:
        seen[rec.production_date] = seen.get(rec.production_date, 0) + 1

    for month, count in seen.items():
        if count > 1:
            flags.append(
                Flag(
                    code="duplicate_month",
                    severity="severe",
                    message=f"Production month {month} appears {count} times in this history.",
                    penalty=20,
                    workflow_impact=["type_curve_fitting", "decline_forecasting", "analog_analytics"],
                )
            )
    return flags


def check_missing_months(history: ProductionHistory) -> list[Flag]:
    """Flag gaps in the monthly production sequence."""
    records = history.sorted_records
    if len(records) < 2:
        return []

    flags = []
    gaps: list[str] = []
    for prev, curr in zip(records, records[1:]):
        py, pm = _month_key(prev.production_date)
        cy, cm = _month_key(curr.production_date)
        expected = _next_month(py, pm)
        while expected != (cy, cm):
            gaps.append(f"{expected[0]:04d}-{expected[1]:02d}")
            expected = _next_month(*expected)

    if gaps:
        sample = ", ".join(gaps[:5])
        suffix = f" (+{len(gaps) - 5} more)" if len(gaps) > 5 else ""
        flags.append(
            Flag(
                code="missing_months",
                severity="moderate" if len(gaps) <= 3 else "severe",
                message=f"Missing {len(gaps)} month(s) in production sequence: {sample}{suffix}.",
                penalty=8 if len(gaps) <= 3 else 15,
                workflow_impact=["decline_forecasting", "type_curve_fitting"],
            )
        )
    return flags


def _parse_month(value: str) -> datetime:
    """Parse a production month from YYYY-MM or YYYY-MM-DD."""
    for fmt in (DATE_FORMAT, "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise ValueError(f"Cannot parse production month from {value!r}")


def check_first_prod_before_completion(history: ProductionHistory) -> list[Flag]:
    """Flag first production that precedes the completion date."""
    if not history.completion_date:
        return []

    first_prod = history.inferred_first_production
    if not first_prod:
        return []

    completion = datetime.strptime(history.completion_date, "%Y-%m-%d")
    first = _parse_month(first_prod)
    if first.replace(day=1) < completion.replace(day=1):
        return [
            Flag(
                code="first_prod_before_completion",
                severity="severe",
                message=(
                    f"First production ({first_prod}) occurs before completion "
                    f"({history.completion_date})."
                ),
                penalty=20,
                workflow_impact=["type_curve_fitting", "decline_forecasting", "aries_economics"],
            )
        ]
    return []


def check_impossible_rates(history: ProductionHistory, priors: BasinPriors) -> list[Flag]:
    """Flag daily rates that exceed physical limits for the basin."""
    norms = priors.for_basin(history.basin)
    max_oil = norms["max_oil_bbl_per_day"]
    max_gas = norms["max_gas_mcf_per_day"]
    flags = []

    for rec in history.sorted_records:
        days = rec.days_on or 30
        if days <= 0:
            continue
        if rec.oil_bbl is not None:
            oil_rate = rec.oil_bbl / days
            if oil_rate > max_oil:
                flags.append(
                    Flag(
                        code="impossible_rate",
                        severity="severe",
                        message=(
                            f"Oil rate for {rec.production_date} is {oil_rate:,.0f} bbl/d, "
                            f"above the basin ceiling ({max_oil:,.0f} bbl/d)."
                        ),
                        penalty=18,
                        workflow_impact=["type_curve_fitting", "analog_analytics"],
                    )
                )
        if rec.gas_mcf is not None:
            gas_rate = rec.gas_mcf / days
            if gas_rate > max_gas:
                flags.append(
                    Flag(
                        code="impossible_rate",
                        severity="severe",
                        message=(
                            f"Gas rate for {rec.production_date} is {gas_rate:,.0f} mcf/d, "
                            f"above the basin ceiling ({max_gas:,.0f} mcf/d)."
                        ),
                        penalty=18,
                        workflow_impact=["type_curve_fitting", "analog_analytics"],
                    )
                )
    return flags


def check_analog_outlier(history: ProductionHistory, priors: BasinPriors) -> list[Flag]:
    """Flag peak rates that are far above nearby analog wells with similar vintage."""
    norms = priors.for_basin(history.basin)
    analog_oil = norms["peak_oil_bbl_per_month"]
    analog_gas = norms["peak_gas_mcf_per_month"]

    oil_vals = [r.oil_bbl for r in history.sorted_records if r.oil_bbl is not None and r.oil_bbl > 0]
    gas_vals = [r.gas_mcf for r in history.sorted_records if r.gas_mcf is not None and r.gas_mcf > 0]
    flags = []

    if oil_vals:
        peak_oil = max(oil_vals)
        if peak_oil > analog_oil * ANALOG_OUTLIER_MULTIPLIER:
            mult = peak_oil / analog_oil
            vintage = history.vintage_year or "similar vintage"
            flags.append(
                Flag(
                    code="analog_outlier",
                    severity="severe",
                    message=(
                        f"This oil rate ({peak_oil:,.0f} bbl/mo) is {mult:.0f}x higher than nearby wells "
                        f"with {vintage} completion vintage (analog median {analog_oil:,.0f} bbl/mo)."
                    ),
                    penalty=15,
                    workflow_impact=["type_curve_fitting", "analog_analytics", "aries_economics"],
                )
            )

    if gas_vals:
        peak_gas = max(gas_vals)
        if peak_gas > analog_gas * ANALOG_OUTLIER_MULTIPLIER:
            mult = peak_gas / analog_gas
            vintage = history.vintage_year or "similar vintage"
            flags.append(
                Flag(
                    code="analog_outlier",
                    severity="moderate",
                    message=(
                        f"This gas rate ({peak_gas:,.0f} mcf/mo) is {mult:.0f}x higher than nearby wells "
                        f"with {vintage} completion vintage (analog median {analog_gas:,.0f} mcf/mo)."
                    ),
                    penalty=10,
                    workflow_impact=["analog_analytics"],
                )
            )
    return flags


def check_phase_swap(history: ProductionHistory, priors: BasinPriors) -> list[Flag]:
    """Flag intervals where gas and oil appear swapped relative to the rest of the history."""
    ratios: list[tuple[str, float]] = []
    for rec in history.sorted_records:
        if rec.oil_bbl and rec.gas_mcf and rec.oil_bbl > 0 and rec.gas_mcf > 0:
            ratios.append((rec.production_date, rec.gas_mcf / rec.oil_bbl))

    if len(ratios) < PHASE_SWAP_MIN_MONTHS + 1:
        return []

    high_gor = [month for month, ratio in ratios if ratio >= 1.2]
    low_gor = [month for month, ratio in ratios if ratio < 0.85]

    if len(high_gor) >= 2 and len(low_gor) >= PHASE_SWAP_MIN_MONTHS:
        sample = low_gor[0]
        end = low_gor[-1]
        return [
            Flag(
                code="phase_swap",
                severity="severe",
                message=(
                    f"Gas and oil appear swapped for {len(low_gor)} months "
                    f"({sample} through {end})."
                ),
                penalty=18,
                workflow_impact=["type_curve_fitting", "decline_forecasting", "aries_economics"],
            )
        ]
    return []


def check_reporting_source_change(history: ProductionHistory) -> list[Flag]:
    """Flag abrupt rate changes at reporting source boundaries."""
    records = history.sorted_records
    sourced = [r for r in records if r.reporting_source]
    if len(sourced) < 2:
        return []

    flags = []
    for prev, curr in zip(sourced, sourced[1:]):
        if prev.reporting_source == curr.reporting_source:
            continue
        if prev.oil_bbl and curr.oil_bbl and prev.oil_bbl > 0:
            change = abs(curr.oil_bbl - prev.oil_bbl) / prev.oil_bbl
            if change >= REPORTING_CHANGE_THRESHOLD:
                flags.append(
                    Flag(
                        code="reporting_source_change",
                        severity="moderate",
                        message=(
                            f"The decline curve changes abruptly after a reporting source change "
                            f"({prev.reporting_source} -> {curr.reporting_source}) at {curr.production_date} "
                            f"(oil volume shifted {change:.0%})."
                        ),
                        penalty=12,
                        workflow_impact=["decline_forecasting", "type_curve_fitting", "aries_economics"],
                    )
                )
                break
    return flags


def check_allocation_artifact(history: ProductionHistory) -> list[Flag]:
    """Flag flat cumulative production patterns that suggest allocation rather than metered data."""
    records = history.sorted_records
    if len(records) < MIN_STABLE_MONTHS_POST_CLEANUP + 2:
        return []

    oil = [r.oil_bbl for r in records if r.oil_bbl is not None]
    if len(oil) < MIN_STABLE_MONTHS_POST_CLEANUP + 2:
        return []

    window = oil[-MIN_STABLE_MONTHS_POST_CLEANUP:]
    if max(window) <= 0:
        return []

    spread = (max(window) - min(window)) / max(window)
    if spread < 0.02:
        return [
            Flag(
                code="allocation_artifact",
                severity="moderate",
                message=(
                    f"Oil volumes are nearly flat for the last {MIN_STABLE_MONTHS_POST_CLEANUP} months "
                    f"— possible allocation artifact rather than measured production."
                ),
                penalty=10,
                workflow_impact=["decline_forecasting", "type_curve_fitting"],
            )
        ]
    return []


def check_shut_in_recovery(history: ProductionHistory) -> list[Flag]:
    """Flag zero-production months followed by large rate spikes."""
    records = history.sorted_records
    flags = []
    for prev, curr in zip(records, records[1:]):
        prev_oil = prev.oil_bbl or 0
        curr_oil = curr.oil_bbl or 0
        if prev_oil == 0 and curr_oil > 0:
            prior_positive = [r.oil_bbl for r in records if (r.oil_bbl or 0) > 0]
            if prior_positive:
                baseline = median(prior_positive)
                if baseline > 0 and curr_oil > baseline * RATE_SPIKE_MULTIPLIER:
                    flags.append(
                        Flag(
                            code="shut_in_recovery",
                            severity="moderate",
                            message=(
                                f"Production resumes at {curr.production_date} with a rate spike "
                                f"({curr_oil:,.0f} bbl/mo vs prior median {baseline:,.0f} bbl/mo) "
                                f"after a shut-in period."
                            ),
                            penalty=8,
                            workflow_impact=["decline_forecasting", "type_curve_fitting"],
                        )
                    )
                    break
    return flags
