"""Data structures for monthly production histories."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from prodsmith.config import DATE_FORMAT


@dataclass
class MonthlyRecord:
    """One month of reported production for a well."""

    production_date: str  # YYYY-MM
    oil_bbl: float | None = None
    gas_mcf: float | None = None
    water_bbl: float | None = None
    days_on: int | None = None
    reporting_source: str | None = None

    @property
    def parsed_date(self) -> datetime:
        return datetime.strptime(self.production_date, DATE_FORMAT)


@dataclass
class ProductionHistory:
    """Monthly production history for a single well."""

    api_number: str
    records: list[MonthlyRecord]
    basin: str = "permian_delaware"
    completion_date: str | None = None
    first_production_date: str | None = None
    lateral_length_ft: float | None = None
    vintage_year: int | None = None

    @property
    def sorted_records(self) -> list[MonthlyRecord]:
        return sorted(self.records, key=lambda r: r.parsed_date)

    @property
    def n_months(self) -> int:
        return len(self.records)

    @property
    def inferred_first_production(self) -> str | None:
        if self.first_production_date:
            return self.first_production_date
        positive = [
            r
            for r in self.sorted_records
            if (r.oil_bbl or 0) > 0 or (r.gas_mcf or 0) > 0 or (r.water_bbl or 0) > 0
        ]
        return positive[0].production_date if positive else None

    @classmethod
    def from_dict(cls, d: dict) -> ProductionHistory:
        records = [MonthlyRecord(**r) for r in d["records"]]
        return cls(
            api_number=d["api_number"],
            records=records,
            basin=d.get("basin", "permian_delaware"),
            completion_date=d.get("completion_date"),
            first_production_date=d.get("first_production_date"),
            lateral_length_ft=d.get("lateral_length_ft"),
            vintage_year=d.get("vintage_year"),
        )

    @classmethod
    def from_json(cls, path: str | Path) -> ProductionHistory:
        with open(path) as f:
            return cls.from_dict(json.load(f))
