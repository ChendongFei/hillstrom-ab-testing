"""Analysis of the Hillstrom email experiment.

Compares two-week purchase conversion between two email groups and a no-email
control, and writes the tables and charts to reports/. Run src.download first.
"""

import hashlib
import json
import sqlite3
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import optimize, stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import (
    confint_proportions_2indep,
    proportion_effectsize,
    proportions_ztest,
)

ROOT = Path(__file__).resolve().parents[1]
ARMS = ["No E-Mail", "Mens E-Mail", "Womens E-Mail"]
CONTROL = ARMS[0]

# checksum of the Kaggle file, so a changed file is noticed
EXPECTED_SHA256 = "0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece"

BOOTSTRAP_SEED = 20261115
BOOTSTRAP_REPS = 3000


def binary_effect(x, n, y, m):
    """Compare x conversions out of n with y out of m.

    Two-proportion z-test with Newcombe intervals. The family interval is
    97.5%, a Bonferroni correction for two comparisons.
    """
    if not (0 <= x <= n and 0 <= y <= m and n > 0 and m > 0):
        raise ValueError("Invalid binomial counts")
    if x + y in (0, n + m):
        # nobody or everybody converted
        p_value = 1.0
    else:
        p_value = float(proportions_ztest([x, y], [n, m])[1])
    ci = confint_proportions_2indep(x, n, y, m, method="newcombe", compare="diff")
    family_ci = confint_proportions_2indep(
        x, n, y, m, method="newcombe", compare="diff", alpha=0.025
    )
    return {
        "effect": x / n - y / m,
        "relative_lift": (x / n) / (y / m) - 1 if y else None,
        "p_value": p_value,
        "ci_low": ci[0],
        "ci_high": ci[1],
        "family_ci_low": family_ci[0],
        "family_ci_high": family_ci[1],
    }


def validate(d):
    """Basic checks on the raw data.

    Identical rows are kept: there is no customer ID, so they can be
    different people.
    """
    required = {
        "recency", "history_segment", "history", "mens", "womens", "zip_code",
        "newbie", "channel", "segment", "visit", "conversion", "spend",
    }
    if set(d.columns) != required or d.isna().any().any():
        raise ValueError("Schema or missing-value failure")
    if set(d.segment) != set(ARMS):
        raise ValueError("Unexpected experimental arms")
    for c in ["mens", "womens", "newbie", "visit", "conversion"]:
        if not d[c].isin([0, 1]).all():
            raise ValueError("Nonbinary " + c)
    for c in ["history", "spend", "recency"]:
        if not np.isfinite(d[c]).all() or (d[c] < 0).any():
            raise ValueError("Invalid " + c)
    if not d.recency.between(1, 12).all():
        raise ValueError("Recency outside source definition")
    if (d.conversion > d.visit).any() or ((d.spend > 0) != (d.conversion == 1)).any():
        raise ValueError("Outcome inconsistency")
    return d.copy()


def bootstrap_difference(a, b, seed=BOOTSTRAP_SEED, reps=BOOTSTRAP_REPS):
    """95% percentile bootstrap interval for mean(a) - mean(b).

    Most spend values are 0, so it resamples counts of the unique values,
    which is the same as resampling rows but faster.
    """
    rng = np.random.default_rng(seed)
    a_values, a_counts = np.unique(a, return_counts=True)
    b_values, b_counts = np.unique(b, return_counts=True)
    draws_a = rng.multinomial(len(a), a_counts / len(a), size=reps) @ a_values / len(a)
    draws_b = rng.multinomial(len(b), b_counts / len(b), size=reps) @ b_values / len(b)
    return np.quantile(draws_a - draws_b, [0.025, 0.975])


def load_data():
    raw_path = ROOT / "data" / "hillstrom.csv"
    digest = hashlib.sha256(raw_path.read_bytes()).hexdigest()
    if digest != EXPECTED_SHA256:
        raise ValueError("Source checksum changed; investigate before analysis")
    d = validate(pd.read_csv(raw_path))
    duplicate_rows = int(d.duplicated().sum())
    # typo in the source data
    d.zip_code = d.zip_code.replace({"Surburban": "Suburban"})
    d.to_csv(ROOT / "data" / "cleaned.csv", index=False)
    return d, digest, duplicate_rows


def write_audit(d, digest, duplicate_rows, out):
    counts = d.segment.value_counts().reindex(ARMS)
    audit = {
        "rows": len(d),
        "columns": len(d.columns),
        "missing_values": int(d.isna().sum().sum()),
        "identical_rows_beyond_first_retained": duplicate_rows,
        "verified_customer_duplicates": "unknown: no customer ID",
        "sha256": digest,
        "counts": counts.to_dict(),
        "srm_p_value": float(stats.chisquare(counts)[1]),
        "srm_expected": "1:1:1",
        "rows_removed": 0,
        "cleaning": ["Surburban normalized to Suburban"],
    }
    (out / "audit.json").write_text(json.dumps(audit, indent=2))
    return audit


def group_summary(d):
    summary = (
        d.groupby("segment")
        .agg(
            n=("conversion", "size"),
            conversions=("conversion", "sum"),
            conversion_rate=("conversion", "mean"),
            visit_rate=("visit", "mean"),
            revenue_per_customer=("spend", "mean"),
        )
        .reindex(ARMS)
    )
    return summary


def primary_effects(d):
    control = d[d.segment == CONTROL]
    rows = []
    for arm in ARMS[1:]:
        a = d[d.segment == arm]
        rows.append(
            {
                "arm": arm,
                **binary_effect(
                    a.conversion.sum(), len(a),
                    control.conversion.sum(), len(control),
                ),
            }
        )
    results = pd.DataFrame(rows)
    results["p_holm"] = multipletests(results.p_value, method="holm")[1]
    return results


def head_to_head(d, primary):
    """Compare the two emails directly, with Holm over all three tests."""
    mens = d[d.segment == "Mens E-Mail"]
    womens = d[d.segment == "Womens E-Mail"]
    effect = binary_effect(
        mens.conversion.sum(), len(mens), womens.conversion.sum(), len(womens)
    )
    all_p = list(primary.p_value) + [effect["p_value"]]
    effect["p_holm_all_three"] = multipletests(all_p, method="holm")[1][-1]
    return pd.DataFrame([{"comparison": "Mens E-Mail vs Womens E-Mail", **effect}])


def revenue_effects(d):
    """Difference in spend per customer: Welch t-test and bootstrap.

    About 99% of customers spend nothing, so the bootstrap checks whether
    the t interval holds up with such skewed data.
    """
    control = d[d.segment == CONTROL]
    rows = []
    for arm in ARMS[1:]:
        a = d[d.segment == arm]
        test = stats.ttest_ind(a.spend, control.spend, equal_var=False)
        ci = test.confidence_interval()
        boot = bootstrap_difference(a.spend.to_numpy(), control.spend.to_numpy())
        rows.append(
            {
                "arm": arm,
                "effect": a.spend.mean() - control.spend.mean(),
                "p_value": test.pvalue,
                "ci_low": ci.low,
                "ci_high": ci.high,
                "bootstrap_low": boot[0],
                "bootstrap_high": boot[1],
            }
        )
    return pd.DataFrame(rows)


def baseline_balance(d):
    """Standardized mean differences between each email group and control."""
    features = pd.concat(
        [
            d[["history", "recency", "mens", "womens", "newbie"]],
            pd.get_dummies(d[["channel", "zip_code"]], dtype=int),
        ],
        axis=1,
    )
    rows = []
    for arm in ARMS[1:]:
        for c in features:
            x = features.loc[d.segment == arm, c]
            y = features.loc[d.segment == CONTROL, c]
            sd = np.sqrt((x.var() + y.var()) / 2)
            rows.append(
                {"arm": arm, "feature": c, "smd": (x.mean() - y.mean()) / sd if sd else 0}
            )
    return pd.DataFrame(rows)


def power_planning(d, counts):
    """Minimum detectable effect at this sample size, and sample sizes for
    a future test. Uses the control conversion rate and alpha 0.025 per test.
    """
    control = d[d.segment == CONTROL]
    p0 = control.conversion.mean()
    n = int(counts.min())
    power = NormalIndPower()
    mde = optimize.brentq(
        lambda delta: power.power(
            abs(proportion_effectsize(p0 + delta, p0)), n, alpha=0.025
        )
        - 0.8,
        1e-6,
        0.1,
    )
    plans = []
    for delta in [0.001, 0.002, 0.003, 0.005]:
        h = abs(proportion_effectsize(p0 + delta, p0))
        plans.append(
            {
                "absolute_effect": delta,
                "relative_effect": delta / p0,
                "baseline": p0,
                "alpha_per_comparison": 0.025,
                "power_at_current_n": power.power(h, n, alpha=0.025),
                "n_per_arm_80pct": int(np.ceil(power.solve_power(h, power=0.8, alpha=0.025))),
            }
        )
    summary = {
        "mde_80pct_absolute": mde,
        "n_per_arm": n,
        "baseline_from_observed_control": p0,
    }
    return pd.DataFrame(plans), summary, mde


def run_sql(d, name):
    """Run one query from sql/ against the customer table in SQLite."""
    with sqlite3.connect(":memory:") as con:
        d.to_sql("customers", con, index=False)
        query = (ROOT / "sql" / name).read_text()
        return pd.read_sql_query(query, con)


def sql_check(d, out):
    """Group summary and lifts in SQL, saved next to the Python results."""
    run_sql(d, "metrics.sql").to_csv(out / "sql_metrics.csv", index=False)
    lift = run_sql(d, "lift.sql")
    lift.to_csv(out / "sql_lift.csv", index=False)
    return lift


def make_plots(summary, results, d, out):
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.dpi": 160,
            "axes.titleweight": "bold",
        }
    )

    fig, ax = plt.subplots(figsize=(9, 4.5))
    effects_pp = results.effect.to_numpy() * 100
    errors = (
        np.array(
            [results.effect - results.family_ci_low, results.family_ci_high - results.effect]
        )
        * 100
    )
    ax.errorbar(
        effects_pp, [1, 0], xerr=errors, fmt="o", color="#176B87", capsize=5
    )
    ax.set_yticks([1, 0], results.arm)
    ax.axvline(0, color="#999999", linestyle="--")
    ax.set_xlabel("Conversion lift vs no email (percentage points)")
    ax.set_title("Email assignment increased two-week conversion", loc="left", pad=18)
    fig.text(
        0.02,
        0.02,
        "97.5% Newcombe intervals (Bonferroni for two comparisons)",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(out / "conversion_effects.png")
    plt.close(fig)

    fig, axs = plt.subplots(1, 2, figsize=(10, 4.5))
    axs[0].bar(
        ["No email", "Mens", "Womens"],
        summary.conversion_rate * 100,
        color=["#A5B4C0", "#176B87", "#38A3A5"],
    )
    axs[0].set_ylabel("Conversion (%)")
    axs[0].set_title("Conversion by assigned arm")
    axs[1].hist(d.loc[d.spend > 0, "spend"], bins=30, color="#176B87")
    axs[1].set_title("Positive spend distribution")
    axs[1].set_xlabel("Spend (source dollars)")
    axs[1].set_ylabel("Purchasing customers")
    fig.suptitle("64,000 customers • two-week observation window", fontweight="bold")
    fig.tight_layout()
    fig.savefig(out / "eda.png")
    plt.close(fig)


def main():
    out = ROOT / "reports"
    out.mkdir(exist_ok=True)

    d, digest, duplicate_rows = load_data()
    audit = write_audit(d, digest, duplicate_rows, out)

    summary = group_summary(d)
    summary.to_csv(out / "group_summary.csv")
    d.describe(include="all").to_csv(out / "eda_summary.csv")

    results = primary_effects(d)
    results.to_csv(out / "primary_effects.csv", index=False)

    h2h = head_to_head(d, results)
    h2h.to_csv(out / "head_to_head.csv", index=False)

    revenue = revenue_effects(d)
    revenue.to_csv(out / "revenue_exploratory.csv", index=False)

    balance = baseline_balance(d)
    balance.to_csv(out / "baseline_balance.csv", index=False)

    counts = d.segment.value_counts().reindex(ARMS)
    plans, power_summary, mde = power_planning(d, counts)
    power_summary["observed_effect_over_mde"] = {
        arm: effect / mde for arm, effect in zip(results.arm, results.effect)
    }
    plans.to_csv(out / "power_planning.csv", index=False)
    (out / "power_summary.json").write_text(json.dumps(power_summary, indent=2))

    lift = sql_check(d, out)
    # SQL and Python have to give the same lifts
    sql_effects = lift.set_index("segment").loc[results.arm, "abs_lift"].to_numpy()
    if not np.allclose(sql_effects, results.effect.to_numpy()):
        raise ValueError("SQL and Python lifts disagree")
    make_plots(summary, results, d, out)

    lines = [
        "# Results\n",
        "Written by src/analysis.py.\n",
        summary.to_markdown(),
        "\n## Primary comparisons\n",
        results.to_markdown(index=False),
        "\n## Head-to-head: Mens vs Womens email\n",
        h2h.to_markdown(index=False),
        "\n## Exploratory revenue\n",
        revenue.to_markdown(index=False),
        f'\nSRM p = {audit["srm_p_value"]:.3f}. Largest baseline SMD: {balance.smd.abs().max():.4f}.',
        f"\nMinimum detectable effect at 80% power: {mde * 100:.3f} percentage points "
        f"(observed lifts are {', '.join(f'{v:.1f}x' for v in power_summary['observed_effect_over_mde'].values())} the MDE).",
    ]
    (out / "results.md").write_text("\n".join(lines))

    print(summary.to_string())
    print(results.to_string(index=False))
    print("SRM", audit["srm_p_value"], "MDE", mde)


if __name__ == "__main__":
    main()
