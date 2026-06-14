from prodsmith.config import EXAMPLES_DIR
from prodsmith.history import ProductionHistory
from prodsmith.score import evaluate


def test_clean_example_scores_high():
    history = ProductionHistory.from_json(EXAMPLES_DIR / "clean.json")
    report = evaluate(history)
    assert report.score >= 80
    assert report.tier == "High"
    assert all(r.ready for r in report.readiness if r.workflow == "basic_production_viewing")


def test_analog_outlier_example_not_ready_for_type_curve():
    history = ProductionHistory.from_json(EXAMPLES_DIR / "analog_outlier.json")
    report = evaluate(history)
    assert any(f.code == "analog_outlier" for f in report.flags)
    type_curve = next(r for r in report.readiness if r.workflow == "type_curve_fitting")
    assert not type_curve.ready


def test_phase_swap_recommendation():
    history = ProductionHistory.from_json(EXAMPLES_DIR / "phase_swap.json")
    report = evaluate(history)
    assert "not ready for type-curve fitting" in report.recommendation.lower()


def test_short_history_blocks_type_curve():
    history = ProductionHistory.from_json(EXAMPLES_DIR / "short_history.json")
    report = evaluate(history)
    type_curve = next(r for r in report.readiness if r.workflow == "type_curve_fitting")
    assert not type_curve.ready


def test_all_examples_load():
    for path in sorted(EXAMPLES_DIR.glob("*.json")):
        history = ProductionHistory.from_json(path)
        report = evaluate(history)
        assert isinstance(report.score, int)
        assert path.name.replace(".json", "") in path.name  # sanity
