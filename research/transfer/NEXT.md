# Next decision for the paper

**Prioritize a calibration study across days.** A fixed K was useful for studying transfer. It did not supply an unambiguous positive control in both operating conditions. The next question is whether workload-specific calibration can produce a stable operating range for comparing 30 and 45 s checks. This is a proposed design for a future campaign.

## Smallest useful experiment

1. Preserve the existing one- and three-shopper profiles, 1 Hz rate, generator placement, transaction semantics, initial randomization, warm-up and guard. Keep K = 176 as a fixed-work comparison. Separate these observations from the workload-specific controls.
2. On a development day, use balanced independent 60 s reference/candidate pairs to tune two K values per load toward +4% and +6%. Restrict candidate K and the number of tuning steps in advance. Save the response curve and freeze settings and label criteria before holdout measurement. K is an implementation variable, never a label.
3. On independent days, use new randomized pairs to characterize the frozen doses. Require the confidence interval for the lower dose to fall below 5% and the interval for the higher dose to lie above it. Also set a maximum distance from the intended target in advance so that a very large change cannot count as success. Report unresolved calibration if either requirement fails. Do not repeatedly inspect the interval and collect until it passes.
4. Proceed to reliability validation only on profiles meeting these criteria. Use independent 30 and 45 s executions, shams and actual early exits. Randomly allocate a prespecified subset to mandatory repeats to check the counterfactual cost assumption. Do not treat skipped second pairs as successful outcomes. Compare the number of wrong decisions and invalids, alongside latency and total package joules per attempted change.

## Planning and stop conditions

The new four-pair calibration SD for the larger change was 1.054 log percentage points at one shopper and 0.202 at three. Those are imprecise variance estimates. Use them as scenarios when planning precision, then allow for day-to-day variation. For example, with a working SD of 1.05 log points, a target half-width of 0.5 log points and independent normal pair effects, about 20 pairs are needed for a two-sided 95% t interval. That is roughly one hour per dose and load at the observed 178 seconds per 60 s pair. Spread the observations across multiple days. Estimate the additional day component before finalizing any confirmatory sample size.

For a separate validation, 72 clean independent negatives with no alerts barely put the two-sided exact upper limit below 5%. The earlier planning table shows an illustrative 173 low cases and 137 high cases for about 90% marginal power per criterion if error and detection rates are 1% and 90%. These figures do not account for clustering, simultaneous claims or invalids. A nine-hour window can support characterization. A broad certification study needs more time.

After a profile passes, transfer the procedure to another SUT and revision pair. Choose a distinct unit of work and a non-CPU regression mechanism. Report time and energy spent calibrating, rebuilding, switching revisions and investigating alerts. Estimate production exposure and fix rates independently before using break-even as an operational decision.
