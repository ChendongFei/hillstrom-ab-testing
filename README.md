# Hillstrom Email A/B Test

Did two promotional emails get more customers to buy than no email? This project analyses Kevin Hillstrom's public dataset of 64,000 customers, who were randomly assigned to a men's email, a women's email or no email and followed for two weeks.

**Tools:** Python (pandas, SciPy, statsmodels, Matplotlib), SQL (SQLite)

This started as a course project in 2025. It was reorganized for GitHub in 2026, with tests and SQL queries added.

## Results

| Group | Customers | Purchases | Conversion |
|---|---:|---:|---:|
| No email | 21,306 | 122 | 0.573% |
| Men's email | 21,307 | 267 | 1.253% |
| Women's email | 21,387 | 189 | 0.884% |

| Comparison | Difference | 95% CI | Holm-adjusted p |
|---|---:|---:|---:|
| Men's vs no email | +0.68 pp | [0.50, 0.86] | < 0.001 |
| Women's vs no email | +0.31 pp | [0.15, 0.47] | < 0.001 |
| Men's vs women's | +0.37 pp | [0.17, 0.57] | < 0.001 |

Both emails increased purchases, by about 68 and 31 per 10,000 customers. The men's email also beat the women's email directly.

**Recommendation:** prioritize the men's email, but check the effect on profit in a new test before a full rollout. The data is from 2008 and has no margins, email costs or unsubscribes.

![Conversion lift of each email](reports/conversion_effects.png)

## Checks

- **Sample ratio mismatch:** the group sizes fit an equal three-way split (chi-square p = 0.90).
- **Balance:** the groups look alike before the emails. The largest standardized difference is 0.014.
- **Power:** with about 21,300 customers per group, the test could detect a lift of 0.25 pp with 80% power. Both lifts are larger than that.
- **SQL:** `sql/lift.sql` calculates the same lifts as the Python code.

## How to run

Python 3.12:

```bash
python -m pip install -r requirements.txt
python -m src.download
python -m src.analysis
python -m pytest
```

The data comes from [Kaggle](https://www.kaggle.com/datasets/bofulee/kevin-hillstrom-minethatdata-e-mailanalytics) and is not stored in this repository.

## Files

- `src/analysis.py`: tests, checks and charts, writes to `reports/`
- `sql/`: conversion, lift and SRM in SQL
- `tests/`: run on every push with GitHub Actions
- `docs/methodology.md`: why these tests were used
- `docs/business_conclusion.md`: revenue and recommendation

## Limitations

- There is no customer ID, so the 6,562 rows that repeat another row could be different people. They are kept.
- The data does not show whether the emails were delivered or how the random assignment was done.
- The result is for one retailer in 2008 and may not hold elsewhere.

Dataset: [Kevin Hillstrom's 2008 post](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html).
