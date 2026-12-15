# Adaptive overnight energy regression study

**Online Boutique on a dedicated single-node MicroK8s benchmark host**

## Five answers

1. **Did five minutes improve stability?** The 300 s to 120 s CV ratio for package J/checkout was **0.60** (95% block-bootstrap interval 0.37 to 0.94). The interval favors 300 s. The protocol specified no materiality margin.
2. **How large was the injected effect?** Four fresh 60 s confirmation pairs estimated **1.86%** at K = 51. The estimate fell inside the +1.5% to +2.5% target.
3. **How often did alerts fire?** 15 s × 1 AA 1/8, 15 s × 1 AB 6/8, 15 s × 2 AA 1/8, 15 s × 2 AB 8/8, 300 s × 1 AA 0/8, 300 s × 1 AB 8/8
4. **Which policy merits independent validation?** **300 s × 1 per arm**, averaging roughly 658.5 s and 27,502 package J per complete decision across A/A and A/B. It met both point targets and had the lowest mean observed wall cost among qualifying policies.
5. **What remains uncertain?** False alarms are sparsely estimated, runs share one host and session, and a checkout CPU intervention represents one regression mechanism. Package energy includes background work and the co-located generator.

## Execution and accounting

### Why testing ended after eight complete blocks

The first run of block 9 was a 300-second B arm. It recorded 12,162 failed HTTP requests out of 104,879 (11.60%), mostly homepage requests, with a separate burst of 277 checkout failures. Kubernetes recorded a new restart of both currencyservice and paymentservice. Their previous containers exited with code 137. Containerd recorded kill events matching their container IDs at 04:47:40 UTC and 04:48:11 UTC, aligned with the two error bursts. The available evidence does not establish who or what initiated the kills. The journal and the exact operation breakdown are preserved in incident-evidence.json. A retrospective native Prometheus export is included with the failed run and excluded from effect estimation.

The next two scheduled runs failed the pinned pod-state check before any load started. The registered diagnosis still found the changed restart state, so the controller stopped load and preserved all remaining schedule rows as unrun. Eight complete independent blocks are available. The protocol does not authorize replaying a functional failure or pooling results across the changed service state. Restoration verified the original checkout template, image digests, one replica per service, application readiness, and a successful mock checkout. Only the checkout template was changed by the study.

The trace spans the study from 2026-12-14T21:02:00+00:00 through 2026-12-15T05:17:40.535347+00:00 (8.261 h). The monotonic deadline was set to correspond to 2026-12-15T09:02:00+00:00. Verified original checkout spec, running image IDs, application readiness and frontend health. The second system was deferred.

The ZIP’s START-HERE.md and the separate protocol attachment were byte-identical. The supplied baseline schedule and adaptive scoring helper were preserved. The run used the locally verified public main revision 578ca64c840b79e410fa6796fcf860d955bf5dc2, an isolated collector with a fresh results directory, and the existing pilot Locust and Prometheus collection code. Pilot results played no part in selection or testing.

| Phase | Plan rows | Valid | Infrastructure invalid | Functional failures | Unrun recorded | Rows omitted or not finalized |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 80 | 80 | 0 | 0 | 0 | 0 |
| test | 384 | 128 | 2 | 1 | 253 | 0 |

The attempt journal records 232 finished attempts, including 2 infrastructure-invalid and 1 functional failures. The elapsed time and package cost include attempts before retry when those intervals are bracketed. run-attempts.csv lists every finished attempt and its raw location. journal.jsonl additionally records interrupted and planned work, switch acknowledgements, cutoff discrepancies, stage boundaries and retry reasons.

Three-user smoke recorded 0 failures, peak CPU 64.5% and p95 latency 12.48 ms. Five users recorded 0 failures, peak CPU 76.8% and p95 latency 18.29 ms. The user count stayed fixed at three.

The closed-loop workload had no think time and used seed 20261119. Warm-up lasted 15 s under load and the cutoff guard lasted 11 s under load. Package energy sums raw Kepler active and idle counter deltas interpolated at the target boundaries. Successful checkout completion rows in the same half-open interval provide the denominator. Pod attribution and throughput are secondary metrics. The retained per-attempt files include HTTP operation mix, latency, failures, generator CPU, temperatures and both energy cutoffs.

The controller checks pod IDs, deployment generation, restart counts, replicas, boot and package labels. Measurement gates require positive work and energy, bracketed native samples, gaps at most 10.5 s, timer drift below 0.5 s, a completed guard, successful Locust exit and failures at most 0.1%. The frozen pilot Locust exit policy is stricter for measured functional failures.

| Interval | Wall s | Package J |
| --- | --- | --- |
| Whole job through trace cutoff | 29,741 | 1,160,277 |
| Initial setup and smoke | 310 | 6,445 |
| Experiment 0 including waits and failed attempts | 10,622 | 445,207 |
| Selection through last guard and stock scoring | 17,278 | 700,730 |
| Adaptive policy selection | 1 | 16 |
| Tuning and confirmation only | 1,773 | 73,425 |
| Independent decisions including inter-decision waits and scoring | 15,053 | 622,093 |
| Restoration | 8 | 86 |
| Post-restoration verification and reporting through trace cutoff | 1,518 | 7,748 |

The trace integrity audit records 5952 native package observations and 0 flagged segment breaks. Interval costs spanning a gap, counter reset, label change or unbracketed boundary are reported as unavailable. Package measurements do not measure electricity at the wall. Final file packaging follows the last trace cutoff.

Independent interpolation from the archived trace cross-checks 229 measured intervals. The largest absolute difference from the original collector was 0.000000 J.

## Experiment 0. Duration and variability

16 complete randomized blocks contribute to the CV estimates. Each block contains one run at each of 15, 30, 60, 120 and 300 s. CV is sample SD divided by the sample mean.

| s | Mean J/checkout | Package J CV | J/checkout CV | App J CV | Throughput CV | Mean run wall s | Mean full-run J | Wall × CV² |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 15 | 0.6809 | 0.832% | 0.922% | 0.980% | 0.644% | 41.49 | 1,713 | 0.003528 |
| 30 | 0.6796 | 0.513% | 0.592% | 0.718% | 0.369% | 56.50 | 2,354 | 0.001983 |
| 60 | 0.6813 | 0.494% | 0.420% | 0.488% | 0.305% | 86.52 | 3,631 | 0.001525 |
| 120 | 0.6811 | 0.441% | 0.309% | 0.527% | 0.177% | 146.59 | 6,158 | 0.001403 |
| 300 | 0.6806 | 0.274% | 0.186% | 0.286% | 0.180% | 326.79 | 13,770 | 0.001126 |

![CV by duration](figures/baseline-cv.png)

![Order, starting temperature and scrape phase](figures/baseline-drift.png)

| Metric | Comparison | CV ratio | Paired 95% interval | Adjacent 3-block 95% interval | Undefined paired draws |
| --- | --- | --- | --- | --- | --- |
| package_j | 300/120 | 0.621 | 0.410 to 1.063 | 0.403 to 1.086 | 0 |
| package_j | 300/15 | 0.329 | 0.202 to 0.541 | 0.165 to 0.510 | 0 |
| package_j | 300/60 | 0.555 | 0.377 to 0.835 | 0.346 to 0.827 | 0 |
| package_j_per_checkout | 300/120 | 0.600 | 0.368 to 0.940 | 0.408 to 1.289 | 0 |
| package_j_per_checkout | 300/15 | 0.201 | 0.109 to 0.335 | 0.120 to 0.349 | 0 |
| package_j_per_checkout | 300/60 | 0.442 | 0.236 to 0.740 | 0.251 to 0.817 | 0 |
| app_j | 300/120 | 0.543 | 0.277 to 1.015 | 0.301 to 1.122 | 0 |
| app_j | 300/15 | 0.292 | 0.155 to 0.482 | 0.141 to 0.492 | 0 |
| app_j | 300/60 | 0.586 | 0.322 to 0.914 | 0.319 to 0.876 | 0 |
| checkout_per_s | 300/120 | 1.016 | 0.623 to 1.770 | 0.506 to 1.886 | 0 |
| checkout_per_s | 300/15 | 0.280 | 0.208 to 0.398 | 0.180 to 0.392 | 0 |
| checkout_per_s | 300/60 | 0.591 | 0.410 to 0.812 | 0.327 to 0.883 | 0 |

Intervals use 20,000 percentile resamples of jointly sampled complete blocks and seed 20261214. The temporal sensitivity repeats the analysis with overlapping runs of three consecutive observed block numbers and truncates each bootstrap sample to the original block count. The analysis is exploratory, and an equivalence margin was not registered.

| Diagnostic against within-duration deviation | Spearman ρ | Runs |
| --- | --- | --- |
| Run order | -0.252 | 80 |
| Package temperature | 0.215 | 80 |
| Scrape phase | 0.076 | 80 |

![Within-run 30-second trajectories](figures/baseline-300s-within-run.png)

Across the 300 s runs, the median last-bin minus first-bin change was -0.10 W and -0.15 successful checkouts/s. The 30 s bins diagnose within-run drift and do not add independent observations.

## Frozen selection and conditional projections

The three ranked winners were 15 s for elapsed cost, 300 s for stability and 300 s for elapsed cost × CV². The final policies were 15 s × 1 per arm, 300 s × 1 per arm, 15 s × 2 per arm.

The five-minute duration entered the policy set with lowest package J/checkout CV, lowest elapsed cost × CV².

| Duration s | Wall s | CV | Wall × CV² |
| --- | --- | --- | --- |
| 15 | 41.49 | 0.922% | 0.003528 |
| 30 | 56.50 | 0.592% | 0.001983 |
| 60 | 86.52 | 0.420% | 0.001525 |
| 120 | 146.59 | 0.309% | 0.001403 |
| 300 | 326.79 | 0.186% | 0.001126 |

| Duration s | Pairs | +0.5% | +1% | +2% | +5% |
| --- | --- | --- | --- | --- | --- |
| 15 | 1 | 36.4% | 48.9% | 73.7% | 100.0% |
| 15 | 2 | 30.7% | 50.0% | 85.4% | 100.0% |
| 30 | 1 | 26.2% | 48.6% | 89.1% | 100.0% |
| 30 | 2 | 21.3% | 51.0% | 95.5% | 100.0% |
| 60 | 1 | 24.2% | 50.7% | 95.2% | 100.0% |
| 60 | 2 | 12.5% | 50.3% | 99.5% | 100.0% |
| 120 | 1 | 15.0% | 49.4% | 100.0% | 100.0% |
| 120 | 2 | 5.4% | 50.1% | 100.0% | 100.0% |
| 300 | 1 | 3.3% | 49.7% | 100.0% | 100.0% |
| 300 | 2 | 0.1% | 50.3% | 100.0% | 100.0% |

![Conditional simulation curves](figures/baseline-conditional-simulation.png)

Each cell uses 10,000 simulated decisions that sample distinct baseline observations within a decision. A constant log shift models the regression. The projections depend on baseline noise and exchangeability, and do not supply independent test replications.

## Experiment 1. Controlled intervention

Four fresh 60 s confirmation pairs estimated **1.86%** at K = 51. The estimate fell inside the +1.5% to +2.5% target.

The K=0 build passed the same three-user smoke gate. Original and K=0 p95 latency were 12.48 and 12.30 ms, with peak CPU 64.5% and 63.9%. The frontend checked expected response markers, including completion of the mock order.

| K | Two pair changes | Geometric change |
| --- | --- | --- |
| 150 | 3.06% / 4.94% | 4.00% |
| 75 | 3.11% / 2.72% | 2.91% |
| 51 | 1.97% / 2.35% | 2.16% |

Confirmation pair changes were 2.16%, 1.39%, 1.69%, 2.18%. The sample SD on the log scale was 0.0038.

The original checkout image carried a locally compiled Go 1.23.4 binary from the pinned upstream revision as a read-only mount while instrumented. Both arms used that same binary. A watcher reloaded a private leased file, and every run checked acknowledgement, token and post-run invocation and operation counts. The counts cover activation through the loaded guard and are separate from the measured-window checkout denominator. Expired settings execute zero extra SHA-256 operations.

## Experiment 2. Independent screening

Within each decision, candidate minus reference on the log J/checkout scale follows the assigned roles even for candidate-first pairs. A decision alerts strictly above +1% after averaging pair log ratios. A/A estimates false alarms and A/B estimates detection at the achieved shift.

| Policy | Type | Alerts/valid | Valid-only exact 95% interval | Attempted | Invalid | Attempted-denominator bounds | Geometric change (bootstrap 95%) | Lag-1 ρ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 15 s × 1 | AA | 1/8 | 0.3% to 52.7% | 9 | 1 | 11.1% to 22.2% | 0.07% (-0.35% to 0.54%) | -0.750 |
| 15 s × 1 | AB | 6/8 | 34.9% to 96.8% | 8 | 0 | 75.0% to 75.0% | 2.01% (1.30% to 2.74%) | -0.107 |
| 15 s × 2 | AA | 1/8 | 0.3% to 52.7% | 8 | 0 | 12.5% to 12.5% | 0.15% (-0.31% to 0.85%) | -0.071 |
| 15 s × 2 | AB | 8/8 | 63.1% to 100.0% | 8 | 0 | 100.0% to 100.0% | 1.82% (1.49% to 2.15%) | 0.179 |
| 300 s × 1 | AA | 0/8 | 0.0% to 36.9% | 8 | 0 | 0.0% to 0.0% | 0.25% (0.04% to 0.48%) | -0.500 |
| 300 s × 1 | AB | 8/8 | 63.1% to 100.0% | 9 | 1 | 88.9% to 100.0% | 1.61% (1.43% to 1.76%) | -0.321 |

The lower attempted-denominator value counts invalid attempts as no alert. For A/A, the upper bound also shows the adverse case when every invalid attempt would have alerted. Effect intervals resample observed decisions for one policy and comparison type at a time. Paired policy differences resample block IDs shared by both policies.

![Exact alert rate intervals](figures/test-alerts.png)

![Decision effect by fresh block](figures/test-block-drift.png)

| Comparison | Left policy | Right policy | Common blocks | Alert difference (95% interval) |
| --- | --- | --- | --- | --- |
| AA | 15s x1 | 15s x2 | 8 | 0.0% (-37.5% to 37.5%) |
| AA | 15s x1 | 300s x1 | 8 | 12.5% (0.0% to 37.5%) |
| AA | 15s x2 | 300s x1 | 8 | 12.5% (0.0% to 37.5%) |
| AB | 15s x1 | 15s x2 | 8 | -25.0% (-62.5% to 0.0%) |
| AB | 15s x1 | 300s x1 | 8 | -25.0% (-62.5% to 0.0%) |
| AB | 15s x2 | 300s x1 | 8 | 0.0% (0.0% to 0.0%) |

| Policy | A/B arm | Runs | Package W | Checkout/s | HTTP p95 ms | Generator CPU s/run | Failures |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 15 s × 1 | A | 8 | 41.95 | 61.73 | 12.54 | 11.12 | 0 |
| 15 s × 1 | B | 8 | 42.50 | 61.31 | 13.11 | 10.98 | 0 |
| 15 s × 2 | A | 16 | 41.78 | 61.62 | 12.61 | 11.14 | 0 |
| 15 s × 2 | B | 16 | 42.25 | 61.21 | 13.13 | 10.98 | 0 |
| 300 s × 1 | A | 8 | 41.97 | 61.64 | 12.62 | 85.45 | 0 |
| 300 s × 1 | B | 8 | 42.31 | 61.15 | 13.12 | 84.68 | 0 |

These run-level descriptive means show whether a change in energy per checkout coincided with a change in power or throughput.

A two-sided exact 95% interval from 0/24 false alarms still reaches about 14.2% under independent decisions. Serial dependence can further limit the information. Treat all observed point targets as screening decisions and use a separate validation campaign.

## Experiment 4. Decision cost and illustrative break-even

| Policy | Type | Valid s/decision | Valid wall s/100 | Valid package J/decision | Valid package J/100 | All attempts wall s | All attempts package J | Cost trace coverage |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 15 s × 1 | AA | 87.45 | 8,745 | 3,503 | 350,292 | 700 | 28,031 | 9/9 |
| 15 s × 1 | AB | 87.17 | 8,717 | 3,504 | 350,377 | 697 | 28,030 | 8/8 |
| 15 s × 2 | AA | 174.43 | 17,443 | 6,983 | 698,254 | 1,395 | 55,860 | 8/8 |
| 15 s × 2 | AB | 174.21 | 17,421 | 7,007 | 700,707 | 1,394 | 56,057 | 8/8 |
| 300 s × 1 | AA | 658.48 | 65,848 | 27,439 | 2,743,891 | 5,268 | 219,511 | 8/8 |
| 300 s × 1 | AB | 658.43 | 65,843 | 27,564 | 2,756,437 | 5,595 | 234,525 | 9/9 |

Full decision cost covers readiness, arm switches, startup, warm-up, measured windows, guards, collection, and replays within the decision. Measured-window joules remain separately available in the run data. The per-decision and per-100 values use full valid decisions. All-attempt totals include the partial decisions and their costs. Selection, deployment, calibration and scoring are separately timed in the job intervals.

The illustrative per-change model uses the gross package joules of complete decisions as a proxy for incremental test cost and charges one same-policy recheck per initial alert. It assumes that the fraction fixed includes follow-up triage, that each change triggers one decision, and that the observed real and sham alert rates apply at the corresponding achieved shift. Local reference joules per checkout stand in for unknown production energy. Break-even operations equal cost per change divided by regression prevalence × detection probability × fraction fixed × reference energy per operation × achieved fractional regression. The favorable and adverse columns combine decision-cost percentiles, alert limits and achieved-effect limits. They are illustrative scenarios.

| Policy | Prevalence | Fixed | J/change with rechecks | Operations | Favorable | Adverse |
| --- | --- | --- | --- | --- | --- | --- |
| 15 s × 1 | 0.1% | 50.0% | 3,943 | 770,707,675 | 386,409,858 | 3,502,018,981 |
| 15 s × 1 | 0.1% | 100.0% | 3,943 | 385,353,838 | 193,204,929 | 1,751,009,490 |
| 15 s × 1 | 1.0% | 50.0% | 3,963 | 77,456,078 | 38,761,650 | 351,106,935 |
| 15 s × 1 | 1.0% | 100.0% | 3,963 | 38,728,039 | 19,380,825 | 175,553,467 |
| 15 s × 1 | 5.0% | 50.0% | 4,050 | 15,833,718 | 7,859,599 | 71,025,782 |
| 15 s × 1 | 5.0% | 100.0% | 4,050 | 7,916,859 | 3,929,799 | 35,512,891 |
| 15 s × 2 | 0.1% | 50.0% | 7,861 | 1,274,001,720 | 955,574,694 | 3,357,194,075 |
| 15 s × 2 | 0.1% | 100.0% | 7,861 | 637,000,860 | 477,787,347 | 1,678,597,038 |
| 15 s × 2 | 1.0% | 50.0% | 7,917 | 128,295,336 | 96,097,151 | 336,664,993 |
| 15 s × 2 | 1.0% | 100.0% | 7,917 | 64,147,668 | 48,048,576 | 168,332,497 |
| 15 s × 2 | 5.0% | 50.0% | 8,162 | 26,454,905 | 19,699,205 | 68,173,636 |
| 15 s × 2 | 5.0% | 100.0% | 8,162 | 13,227,453 | 9,849,602 | 34,086,818 |
| 300 s × 1 | 0.1% | 50.0% | 27,466 | 5,011,409,521 | 4,567,802,697 | 12,291,687,224 |
| 300 s × 1 | 0.1% | 100.0% | 27,466 | 2,505,704,761 | 2,283,901,348 | 6,145,843,612 |
| 300 s × 1 | 1.0% | 50.0% | 27,715 | 505,667,521 | 459,395,958 | 1,234,298,137 |
| 300 s × 1 | 1.0% | 100.0% | 27,715 | 252,833,761 | 229,697,979 | 617,149,069 |
| 300 s × 1 | 5.0% | 50.0% | 28,817 | 105,158,019 | 94,204,930 | 251,419,861 |
| 300 s × 1 | 5.0% | 100.0% | 28,817 | 52,579,009 | 47,102,465 | 125,709,930 |

## Limitations and next experiments

- Validate the chosen alert rule on unseen sessions, a wider range of hosts and several realistic regression classes. With zero false alerts, at least 72 independent A/A decisions are needed for a two-sided exact 95% upper limit under 5%. Dependence or one false alert requires more evidence.
- Establish why the currency and payment containers were killed before another long campaign. Keep container lifecycle evidence alongside the next run journal.

- Replicate the 120 s and 300 s contrast across independent sessions and prespecify a practical stability margin. Track throughput and latency as co-outcomes when changing the generator or load.
- Measure production operations and wall-plug or whole-machine energy separately. The co-located generator, single machine, resource contention, five-second counter cadence and modeled pod attribution constrain interpretation.
- A single randomized session reduces systematic order effects but cannot isolate background maintenance, temperature, exporter overhead or slower drift. The efficiency ranking assumes independent observations and is sensitive to small differences in estimated CV.

## Raw artifacts and reproduction

The original pilot checkout remains separate. baseline-results.csv and test-results.csv use the registered result schema. calibration-results.csv and calibration.json retain the separate tuning runs. run-attempts.csv supplies raw paths, and package-trace.csv plus trace-raw/ preserve native trace samples. manifest.json identifies the software and host. See REPRODUCE.md for the repository-relative commands and artifact inventory.

## Research basis

- Measurement protocol, controls and reproducibility. [Ardito et al., 2019](https://onlinelibrary.wiley.com/doi/10.1155/2019/5284645)
- Repetition and effect-size uncertainty in systems benchmarks. [Kalibera and Jones, 2013](https://kar.kent.ac.uk/33611/45/p63-kaliber.pdf)
- Mutation-based exploration of test workloads for finding energy regressions. [Danglot, Falleri and Rouvoy, 2021](https://arxiv.org/abs/2108.05691)
- Injected energy mutations in Android testing. [μDroid](https://seal.ics.uci.edu/projects/mudroid/)
- Exact interval construction for proportions. [NIST Dataplot](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbici.htm)

## Execution notes

- The two copies of the protocol matched, and the 80 supplied baseline rows matched the helper under the supplied seed. The study clock starts conservatively at the opening UTC minute, 21:02 on 14 December. The detached job watchdog uses the corresponding monotonic deadline.
- The first baseline launcher passed a composite time string to GNU timeout, which rejected it before any benchmark ran. The replacement relies on the registered process group and monotonic deadline. The original smoke outputs were retained and smoke did not need to be rerun.
- An older local checkout held the November collection. The isolated worktree uses the commit that matched GitHub main, while a separate collector directory retains the new run data. The baseline controller was launched before the adaptive wrapper was extended. baseline_controller.py records the initial implementation for reproduction.
- The baseline launcher reused the installed Python and Locust environment from the pilot. Figure generation, Go compilation and statistical analysis are outside active measurement windows. Current application and monitoring configuration remained in place for Experiment 0.
- The positive-control design uses a read-only mount in the existing checkout image, with a second local directory solely for acknowledgement and invocation counters. The armed checkout process has no network control endpoint. The original template and image digest are checked on restoration.
- Package costs use Prometheus-native samples, with measured-window and full-run or full-decision intervals kept separate. The cost model uses per-change decisions with one recheck per alert. No release cadence or batched nightly savings were assumed.
- Git commits use the local task identity Codex <codex@localhost>. The stored CRLF in the originally supplied plan remains byte-for-byte unchanged.

## Departures and diagnostic actions

- baseline at 2026-12-14T23:20:54.480945+00:00 — Checkout counter cutoff race possible
- test at 2026-12-15T04:52:13.461368+00:00 — Unexpected pod replacement, image change or restart
