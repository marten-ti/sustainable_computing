# Adaptive overnight energy regression study

Run autonomously on the designated Online Boutique benchmark server. The only time limit is **12 hours total from start**, including setup, cleanup and reporting. Finish early if complete. Record the deadline and use a monotonic timer and a detached watchdog scoped to this job. Checkpoint the schedule, data and partial REPORT.md after each block. Before starting another unit, check that it fits together with safe restoration and reporting based on observed costs. Never stop or extend sampling because a result looks interesting. Do not wait for human input. Return a report even if incomplete.

Use [marten-ti/sustainable_computing](https://github.com/marten-ti/sustainable_computing). Read README.md, REPORT.md, pipeline.py, research/experiment.py, locustfile.py and infrastructure/README.md. This replaces the fixed overnight schedule. Execute Experiment 0, select and freeze policies using the rules below, calibrate in Experiment 1, run independent comparisons in Experiment 2 and complete Experiment 4. Defer the second system. The bundled Python helper operates offline. Implement the thin server-side wrapper, instrumentation and reporting in an isolated copy. Keep CPU-intensive setup and analysis outside measured runs.

## Setup and safety

- Use an authorized, idle test deployment only. Check the context, namespace, existing jobs and available disk. Stop if this is production, a shared workload would be disrupted, or another benchmark is active. Do not change host tuning, monitoring, unrelated workloads or access controls. No pushes or publication. Keep the existing pilot untouched. Avoid credentials in logs.
- Create a unique dated directory and an isolated checkout of the exact source revision with a fresh results/ path. The collector writes under its repository root. Preserve uncommitted changes elsewhere. Record revision, code hashes, environment and dependency versions, image digests, node and boot ID, CPU governor, temperature, throttling, replicas, restarts, generator placement and scrape interval. Validate endpoints from the live deployment. Run the existing measurement/statistics tests and dry-run the schedule, deadlines, retry IDs and restoration path.
- Use only reversible changes to the dedicated benchmark instance. Before a change, save its original image, config and replica state, test the cleanup command, and register cleanup on failure, interruption and timeout. Use a fail-safe expiry returning injected work to zero. If safe restoration cannot be assured, stay on the original baseline. Keep raw samples and artifacts after cleanup.
- Preserve the pilot workload, three closed-loop users, no think time, fixed Locust seed 20261119, co-located generator, 15 s loaded warm-up and 11 s loaded guard. Keep the original application warm. Use the existing smoke command with verified environment paths.

```bash
"$PY" pipeline.py --mode smoke --host "$SHOP_HOST" --prometheus "$PROMETHEUS_URL" --locust "$LOCUST" --seed 20261119
cat results/smoke_gate.json
```

Check the pilot three-user stage itself for zero failures, peak CPU ≤75% and p95 <100 ms. If five also qualifies, document that the new study fixes the pilot load at three. Use the wrapper with an explicit three-user gate and leave the original smoke output intact. If three fails, diagnose and retry smoke once after recovery in a clean location. If still unhealthy, stop load, audit the saved pilot offline and deliver a diagnostic report.

### Execution contract

Execute baseline-plan.csv first. Generate test-plan.csv only after analyzing Experiment 0. Keep calibration runs separate. For each timed run use research/experiment.py one_run(args, run_id, stage, duration, users, block) with args.host, prometheus, locust, warmup and seed as above. Inspect the checked-out signature. Use unique IDs such as night1-test-b003-i0109-attempt1. The stock CLI rejects regression variants and does not switch them. Verify the active arm separately before every run. Do not launch an additional stock campaign. No overlapping loads.

Persist a journal before and after each run. Include planned ID, real time, arm, readiness, intervention K, status, reason, raw paths, temperature, CPU, switch time, wall seconds and energy. Keep all attempts. Save one final row per scheduled ID in baseline-results.csv or test-results.csv with columns id,status,verified_arm,package_j,checkouts,wall_s. Set status=ok only on verified success. Other rows may have missing values. Use the schedule's role to distinguish reference and sham candidate even when both are A.

- Interpolate the original package active + idle counter deltas at the exact [start, end) boundaries. Count successful checkout completion rows in requests.csv in that interval, reconcile with completed_journeys and investigate mismatches. Keep raw Prometheus samples, application attribution, package W, successful throughput, request mix, failures, generator CPU and p95 latency. Package joules include the load generator and exclude other whole-machine consumption.
- Enforce existing quality checks, including successful Locust exit, failures ≤0.1%, positive energy and completed work, no resets, bracketing samples, gap ≤10.5 s, timer error <0.5 s and completed guard. Check readiness, unexpected restarts and counter identity. Log all deviations. Do not remove unusually high values. Retry a transient monitoring fault once if time permits, replaying the complete baseline block or entire affected two- or four-run comparison with fresh IDs. No retries for unfavorable results or functional failures. Report missing, invalid and functional outcomes separately. After two consecutive infrastructure failures, diagnose once and cease load if unresolved. Never pool data across reboot or configuration changes.
- Collect a continuous package counter trace over the complete job. Mark decision boundaries before variant selection through the last guard and scoring, including startup, waits, switches, recovery and failed attempts. Account separately for setup and calibration. If full-cost data are unavailable, label measured-window energy as partial and estimates separately.

## Experiment 0 · Measure duration effects

Run the supplied baseline-plan.csv on the unchanged application. It contains 16 randomized blocks of 15, 30, 60, 120 and 300 seconds, one run per duration per block. Sixteen doubles the pilot repetition count and keeps this an exploratory study. Keep the November data separate. Regenerate only if missing with python3 study.py baseline in a fresh directory. Record every baseline ID, including invalid or missing rows with a non-ok status. For valid rows, wall_s covers the full run including startup, warm-up, measured window and guard. Use the same boundaries for each duration.

Report sample SD/mean × 100 by duration for package J (pilot continuity), package J/successful checkout (detection metric), attributed app J and throughput. Estimate the 300/120 CV ratio with a 95% percentile interval by resampling complete blocks together 20,000 times, seed 20261214. Flag undefined ratios. Also show 300 vs 15 and 60 s. Plot order, temperature and scrape phase against deviations. Inspect power and throughput in 30 s bins of 300 s runs for drift. Never count bins as independent runs. Explore how the estimate changes when resampling three adjacent blocks together. Report uncertainty, no formal equivalence claim. Compare wall seconds × CV² as a heuristic for cost at fixed relative precision. Carry the five-minute result into the report even if the overnight A/B study cannot test that duration.

## Intermediate analysis · Freeze the adaptive choice

Run python3 study.py select from the study directory containing baseline-results.csv. Preserve selection.json, simulation.csv and test-plan.csv with their hashes before injection. The helper requires all planned IDs and at least 12 complete valid blocks. If fewer survive, report baseline diagnostics and skip unsupported comparisons. Never substitute November data.

For each duration compute T = mean observed wall seconds and CV = sample SD / mean of package J per successful checkout across the same complete blocks. Select one run per arm for each winner.

1. Cheapest minimizes T. Also report full-run package J separately.
2. Most stable minimizes CV.
3. Most efficient minimizes T × CV², a heuristic that assumes independent runs.

Break exact ties toward shorter duration. Deduplicate identical policies. Fill the first vacancy with two repetitions of the cheapest duration per arm. Fill any remaining vacancy with one run of the second-ranked duration by efficiency. Report the full table and the reason 300 s was selected or excluded. Do not change policies after calibration or seeing detection outcomes.

For all five durations, simulation.csv estimates alert rates at +0.5%, +1%, +2% and +5% for one and two pairs. The helper draws distinct baseline observations within each simulated decision, adds a constant log shift and applies the same threshold as Experiment 2. These are exploratory projections conditional on baseline noise and exchangeability. Ten thousand resamples are not ten thousand independent experiments. Keep projections separate from observed outcomes.

## Experiment 1 · Controlled positive control

Target about +2% package J per checkout. A is the same instrumented build with K=0, B has K>0. Prefer a simple benchmark-only Go setting over new dependencies. In the pinned [PlaceOrder handler](https://github.com/GoogleCloudPlatform/microservices-demo/blob/5f4ccc7d1c4312c72e97cba777c4f6a586026e59/src/checkoutservice/main.go) perform K extra SHA-256 operations per checkout over a fixed buffer. Consume the digest, count executions, preserve responses and bound K. A locally mounted, atomically updated setting read by a background watcher can switch between runs. Log an acknowledgement, resolve propagation delays before warm-up and verify invocation counts after. No public control endpoint. Apply equivalent sham operations to A. Avoid sleep, host-wide stress and asymmetric redeploys. [PingCAP failpoint](https://github.com/pingcap/failpoint) is optional if already available. It cannot determine an energy percentage.

Confirm functional parity with the original build and check K=0 versus the original in smoke. Keep calibration separate. Estimate an initial work amount from a short local microbenchmark outside timed windows. Try up to three settings with two randomized 60 s A/B pairs each. Adjust K by 0.02 divided by the observed positive fractional increase, limiting steps to a factor of three. If nonpositive, increase cautiously within the tested bound. Stop tuning when within +1.5% to +2.5% or the attempt limit. Confirm the closest safe setting with four fresh 60 s pairs, balancing AB/BA. Record geometric change and spread. Freeze K and all thresholds before testing. If confirmation is positive but outside the target, proceed at the achieved level and state the miss. If no positive effect or reliable activation, revert and use the A/A fallback. Never label B as exactly 2% by construction.

## Experiment 2 · Validate the selected policies on fresh observations

Use test-plan.csv in order. It schedules up to 24 randomized blocks. Each contains one A/A sham decision and one A/B positive-control decision for every selected policy. Pair order is balanced across successive blocks and reversed for the second pair of a repeated policy. Every decision uses separate observations. Do not reuse baseline or calibration data. Start only complete blocks that fit the overall deadline. If none fit, report projections and the reason. No re-ranking to squeeze in a cheaper policy.

The proposed operational alert is an increase strictly above 1%. Compute each pair's log ratio of candidate to reference package J/checkout, average the log ratios within the decision and exponentiate minus one. Always use assigned roles regardless of run order. Aim for ≥80% detection and ≤5% false alarms at an achieved change near 2%.

Run python3 study.py score with test-results.csv and test-plan.csv in the current directory. The helper prints valid-only counts, geometric changes and two-sided exact 95% binomial intervals. Add attempted and invalid counts, conservative sensitivity treating attempted invalid decisions as failures, achieved effect intervals and paired policy differences by resampling common complete blocks. Inspect temporal drift and dependence. Even 0/24 false alarms gives a two-sided upper limit near 14.2% assuming independence. Treat this as screening and recommend a fresh validation study. If multiple policies meet point targets, nominate the cheapest by observed full decision time and show package energy as a separate trade-off.

**Fallback** If injection is unsafe or unsuccessful, restore the original deployment and verify health. Execute only AA rows of the frozen test plan. Omit AB rows from the results. Report observed false alarms and simulated sensitivity for all five durations. State that real detection remains unmeasured. If monitoring is unreliable, prioritize restoration and report usable partial data.

## Experiment 4 · Cost and morning deliverables

For each policy report actual total wall seconds and package J per decision and per 100 changes. Estimate affected operations to break even as C/(p × q × f × E × r), where C is incremental test J/change including rechecks, p regression prevalence, q detection probability, f fraction fixed, E comparable production J/operation, r fractional regression. Evaluate p = 0.1%, 1%, 5% and f = 50%, 100%. Use achieved effects and corresponding detection rates together. Use local J/checkout only as an illustrative proxy. Propagate uncertainty or show low/high scenarios. No finite payback if the denominator is zero. Compare per-change and nightly scenarios only with explicit assumptions on batch size, release timing and missed work. No inference of wall-plug savings.

Stop load, restore original state and verify health, image, replica counts and absence of injected work. If restoration fails, prioritize safe recovery and prominently report residual changes. Write REPORT.md, run and decision CSVs, plots, manifest, exact reproduction commands, code, logs, failures, costs and raw data locations. Verify counts against schedule, sign under reversed order and costs against timestamps. Keep raw artifacts locally on the server. Return the report and absolute paths through the existing agent conversation. Do not email or publish.

Lead the report with five answers. Did 300 s materially improve stability? What increase was actually injected? How many true and false alerts did each policy produce? Which policy merits independent validation at what cost? What remains uncertain? Separate observations, simulations and scenarios. State time budget used, skipped work and restoration status. Deliver partial results even if interrupted.

## Research basis

The sample counts, thresholds, mutation and policy grid are study choices. The sources motivate measurement controls, replication, cross-version comparisons and uncertainty.

- [Ardito et al. (2019), Methodological Guidelines for Measuring Energy Consumption of Software Applications](https://doi.org/10.1155/2019/5284645)
- [Kalibera & Jones (2013), Rigorous Benchmarking in Reasonable Time](https://kar.kent.ac.uk/33611/45/p63-kaliber.pdf)
- [Danglot et al. (2021), Can We Spot Energy Regressions using Developers Tests?](https://arxiv.org/abs/2108.05691)
- [μDroid, energy-aware mutation testing for Android](https://seal.ics.uci.edu/projects/mudroid/) provides a precedent for injected energy defects in a different setting.
- [NIST exact binomial confidence limits](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbici.htm)
