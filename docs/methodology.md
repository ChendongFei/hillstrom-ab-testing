# Methodology

**Question.** What is the effect of being sent each email on the chance of buying within two weeks? Every assigned customer counts, including those who never visited the site. Looking only at visitors would break the randomization, because the emails also change who visits.

**Main test.** Two-proportion z-test for each email against no email, two-sided at 5%. The groups are large and even the smallest has 122 purchases, so the normal approximation is fine.

**Multiple testing.** There are two main comparisons, so the p-values use the Holm correction. It controls the family-wise error rate like Bonferroni but is less strict.

**Confidence intervals.** Newcombe intervals, because conversion is around 1% and the simple Wald interval is less accurate that close to zero. The chart uses 97.5% intervals to allow for two comparisons.

**Men's vs women's email.** Beating the control does not show which email is better, so they are also compared directly. This test was added after the first two, so its p-value is Holm-adjusted over all three.

**Revenue.** Welch's t-test on spend per customer, including the zeros. About 99% of customers spent nothing, so a bootstrap interval is reported as a check. Revenue is exploratory and not corrected for multiple testing.

**Sample ratio mismatch.** Chi-square test of the group sizes against an equal split. A very small p-value would point to a problem with the assignment or the tracking.

**Power.** Minimum detectable effect at 80% power with alpha 0.025 per comparison, using the control group's conversion rate. It is about 0.25 percentage points. Detecting 0.10 points would need about 117,000 customers per group.

**What could be wrong.** The analysis was planned after the data was available, so it is not preregistered. It also relies on the source's description of the experiment, since the assignment cannot be checked.
