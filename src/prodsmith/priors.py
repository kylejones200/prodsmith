"""Loads basin production priors for analog comparison."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from prodsmith.config import DEFAULT_PRIORS_PATH


@dataclass
class BasinPriors:
    """Regional production norms used for analog and rate checks."""

    peak_oil_bbl_per_month: dict[str, float]
    peak_gas_mcf_per_month: dict[str, float]
    gas_oil_ratio: dict[str, float]
    max_oil_bbl_per_day: dict[str, float]
    max_gas_mcf_per_day: dict[str, float]

    @classmethod
    def load(cls, path: str | Path = DEFAULT_PRIORS_PATH) -> BasinPriors:
        with open(path) as f:
            data = json.load(f)
        return cls(
            peak_oil_bbl_per_month=data["peak_oil_bbl_per_month"],
            peak_gas_mcf_per_month=data["peak_gas_mcf_per_month"],
            gas_oil_ratio=data["gas_oil_ratio"],
            max_oil_bbl_per_day=data["max_oil_bbl_per_day"],
            max_gas_mcf_per_day=data["max_gas_mcf_per_day"],
        )

    def for_basin(self, basin: str) -> dict[str, float]:
        return {
            "peak_oil_bbl_per_month": self.peak_oil_bbl_per_month.get(basin, 25000),
            "peak_gas_mcf_per_month": self.peak_gas_mcf_per_month.get(basin, 40000),
            "gas_oil_ratio": self.gas_oil_ratio.get(basin, 1.5),
            "max_oil_bbl_per_day": self.max_oil_bbl_per_day.get(basin, 2000),
            "max_gas_mcf_per_day": self.max_gas_mcf_per_day.get(basin, 5000),
        }
