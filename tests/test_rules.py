from prodsmith.history import MonthlyRecord, ProductionHistory
from prodsmith.priors import BasinPriors
from prodsmith.rules import (
    check_analog_outlier,
    check_duplicate_months,
    check_first_prod_before_completion,
    check_negative_volumes,
    check_phase_swap,
    check_reporting_source_change,
)


def _history(**overrides) -> ProductionHistory:
    defaults = dict(
        api_number="42-003-00001",
        basin="permian_delaware",
        completion_date="2019-06-15",
        first_production_date="2019-08-01",
        vintage_year=2019,
        records=[
            MonthlyRecord("2019-08", oil_bbl=14000, gas_mcf=21000, water_bbl=7000, days_on=31),
            MonthlyRecord("2019-09", oil_bbl=12000, gas_mcf=18000, water_bbl=6800, days_on=30),
            MonthlyRecord("2019-10", oil_bbl=10000, gas_mcf=15000, water_bbl=6500, days_on=31),
        ],
    )
    defaults.update(overrides)
    return ProductionHistory(**defaults)


def _priors() -> BasinPriors:
    return BasinPriors(
        peak_oil_bbl_per_month={"permian_delaware": 18000},
        peak_gas_mcf_per_month={"permian_delaware": 28000},
        gas_oil_ratio={"permian_delaware": 1.5},
        max_oil_bbl_per_day={"permian_delaware": 1200},
        max_gas_mcf_per_day={"permian_delaware": 3000},
    )


def test_clean_history_has_no_negative_flags():
    assert check_negative_volumes(_history()) == []


def test_negative_volume_flagged():
    rec = MonthlyRecord("2019-08", oil_bbl=-100, gas_mcf=21000, water_bbl=7000, days_on=31)
    flags = check_negative_volumes(_history(records=[rec]))
    assert len(flags) == 1
    assert flags[0].code == "negative_volume"


def test_duplicate_month_flagged():
    records = [
        MonthlyRecord("2019-08", oil_bbl=14000, gas_mcf=21000),
        MonthlyRecord("2019-08", oil_bbl=13000, gas_mcf=19500),
    ]
    flags = check_duplicate_months(_history(records=records))
    assert flags[0].code == "duplicate_month"


def test_first_prod_before_completion_flagged():
    flags = check_first_prod_before_completion(
        _history(completion_date="2019-10-01", first_production_date="2019-07-01")
    )
    assert len(flags) == 1
    assert flags[0].code == "first_prod_before_completion"


def test_analog_outlier_flagged():
    records = [MonthlyRecord("2019-08", oil_bbl=200000, gas_mcf=300000, days_on=31)]
    flags = check_analog_outlier(_history(records=records), _priors())
    assert any(f.code == "analog_outlier" for f in flags)


def test_phase_swap_flagged():
    records = [
        MonthlyRecord("2019-08", oil_bbl=12000, gas_mcf=18000, days_on=31),
        MonthlyRecord("2019-09", oil_bbl=11000, gas_mcf=16500, days_on=30),
        MonthlyRecord("2020-01", oil_bbl=18000, gas_mcf=12000, days_on=31),
        MonthlyRecord("2020-02", oil_bbl=17500, gas_mcf=11600, days_on=29),
        MonthlyRecord("2020-03", oil_bbl=16800, gas_mcf=11200, days_on=31),
        MonthlyRecord("2020-04", oil_bbl=16200, gas_mcf=10800, days_on=30),
    ]
    flags = check_phase_swap(_history(records=records), _priors())
    assert any(f.code == "phase_swap" for f in flags)


def test_reporting_source_change_flagged():
    records = [
        MonthlyRecord("2019-10", oil_bbl=8000, gas_mcf=12000, reporting_source="operator", days_on=31),
        MonthlyRecord("2019-11", oil_bbl=7600, gas_mcf=11400, reporting_source="operator", days_on=30),
        MonthlyRecord("2020-01", oil_bbl=3000, gas_mcf=4500, reporting_source="state", days_on=31),
    ]
    flags = check_reporting_source_change(_history(records=records))
    assert any(f.code == "reporting_source_change" for f in flags)
