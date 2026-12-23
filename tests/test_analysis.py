import numpy as np
import pandas as pd
import pytest
from scipy.stats import chi2_contingency, chisquare

from src.analysis import (
    binary_effect,
    bootstrap_difference,
    head_to_head,
    primary_effects,
    run_sql,
    validate,
)


def make_experiment(groups):
    """Build a small dataset from {arm: (customers, conversions)}."""
    rows = []
    for arm, (n, conversions) in groups.items():
        for i in range(n):
            bought = int(i < conversions)
            rows.append(
                {
                    "recency": 1,
                    "history_segment": "1) $0 - $100",
                    "history": 10.0,
                    "mens": 1,
                    "womens": 0,
                    "zip_code": "Urban",
                    "newbie": 0,
                    "channel": "Web",
                    "segment": arm,
                    "visit": bought,
                    "conversion": bought,
                    "spend": 20.0 * bought,
                }
            )
    return pd.DataFrame(rows)


@pytest.fixture
def experiment():
    return make_experiment(
        {"No E-Mail": (10, 2), "Mens E-Mail": (10, 5), "Womens E-Mail": (12, 3)}
    )


def test_effect_on_simple_numbers():
    result = binary_effect(30, 1000, 10, 1000)
    assert result["effect"] == pytest.approx(0.02)
    assert result["relative_lift"] == pytest.approx(2)
    assert result["ci_low"] < 0.02 < result["ci_high"]
    # the corrected interval is wider
    assert result["family_ci_low"] < result["ci_low"]
    assert result["family_ci_high"] > result["ci_high"]


def test_swapping_groups_flips_the_sign():
    a = binary_effect(30, 1000, 10, 1000)
    b = binary_effect(10, 1000, 30, 1000)
    assert a["effect"] == pytest.approx(-b["effect"])
    assert a["p_value"] == pytest.approx(b["p_value"])


def test_z_test_matches_chi_square():
    table = [[30, 970], [10, 990]]
    p = chi2_contingency(table, correction=False)[1]
    assert binary_effect(30, 1000, 10, 1000)["p_value"] == pytest.approx(p)


def test_no_difference_and_bad_counts():
    assert binary_effect(10, 1000, 10, 1000)["p_value"] == 1
    assert binary_effect(0, 10, 0, 10)["p_value"] == 1
    with pytest.raises(ValueError):
        binary_effect(11, 10, 1, 10)


def test_validate_rejects_missing_values(experiment):
    experiment.loc[0, "history"] = np.nan
    with pytest.raises(ValueError):
        validate(experiment)


def test_validate_rejects_purchase_without_visit(experiment):
    experiment.loc[0, "visit"] = 0
    with pytest.raises(ValueError):
        validate(experiment)


def test_validate_keeps_identical_rows(experiment):
    doubled = pd.concat([experiment, experiment], ignore_index=True)
    assert len(validate(doubled)) == 2 * len(experiment)


def test_bootstrap():
    assert np.allclose(bootstrap_difference(np.ones(10), np.zeros(10)), [1, 1])
    a, b = np.arange(10), np.arange(8)
    first = bootstrap_difference(a, b, reps=100)
    assert np.array_equal(first, bootstrap_difference(a, b, reps=100))


def test_holm_on_the_two_main_comparisons(experiment):
    results = primary_effects(experiment)
    small, large = sorted(results["p_value"])
    expected = [min(2 * small, 1), min(max(2 * small, large), 1)]
    assert sorted(results["p_holm"]) == pytest.approx(expected)


def test_sql_matches_python(experiment):
    lift = run_sql(experiment, "lift.sql").set_index("segment")
    python = primary_effects(experiment).set_index("arm")
    for arm in ["Mens E-Mail", "Womens E-Mail"]:
        assert lift.loc[arm, "abs_lift"] == pytest.approx(python.loc[arm, "effect"])
        assert lift.loc[arm, "relative_lift"] == pytest.approx(python.loc[arm, "relative_lift"])
    counts = experiment["segment"].value_counts()
    assert lift["srm_chisq_component"].sum() == pytest.approx(chisquare(counts)[0])


def test_head_to_head(experiment):
    result = head_to_head(experiment, primary_effects(experiment)).iloc[0]
    assert result["effect"] == pytest.approx(5 / 10 - 3 / 12)
    assert result["p_value"] <= result["p_holm_all_three"] <= 1
