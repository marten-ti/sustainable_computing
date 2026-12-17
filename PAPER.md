# How long is long enough for energy regression testing?

**Workload, benchmark duration and the energy cost of a CI decision**

Research manuscript · 17 December 2026 · Online Boutique on a dedicated Linux host

## Abstract

Energy regression tests consume some of the energy they seek to save. We investigated whether a duration and repetition rule selected on a checkout workload would retain its reliability and economic value when concurrency changed. We randomized 384 validation runs in 96 four-run decisions, crossing one and three closed-loop shoppers with standalone 30 and 45 second measurements at 1 Hz. Two fixed amounts of extra CPU work and an unchanged control were characterized separately from validation.

The same larger code change increased package joules per checkout by 4.38% with one shopper and 5.15% with three at 45 seconds. With one shopper, average package power actually fell as energy per checkout rose. At three shoppers the conditional rule flagged 3/9 larger changes at 30 seconds and 5/9 at 45 seconds. Its earlier result of 28/30 at 45 seconds did not recur. Replaying selective repetition produced the same decisions as mandatory repetition on all 96 cases and used 18.6–33.3% less package energy, depending on the configuration. The evidence cannot establish equivalence or certify either duration for merge blocking.

Under an illustrative three-shopper scenario, the longer conditional check reached modeled energy break-even after fewer affected operations despite consuming more energy per test. This ranking was sensitive to the small number of observed alerts. We propose selecting the cheapest validated policy for a specified system, workload and production exposure, with an explicit option to return no qualifying configuration.

### Research questions

**RQ1.** How does duration affect measurement variability and the probability of alerting on a specified change?

**RQ2.** Which combinations of duration and repetition meet prespecified reliability targets at the lowest full decision cost?

**RQ3.** How does the operating condition of a system under test (SUT) affect calibration, decision cost and energy break-even?

The first two questions extend the November poster. The third follows from a limitation of the preceding studies, which held concurrency constant. This experiment examines transfer within one application and host. Generalization across applications remains an open empirical question.

## 1. Motivation and prior evidence

An energy check in continuous integration (CI) needs a stable unit of useful work and a decision that justifies its cost. Developer tests offer an existing workload for assessing changes [1]. Measurement guidance emphasizes control of execution conditions [2]. Benchmark design must also distinguish repeated observations from independent experimental units [3]. Dynamic execution strategies studied for performance microbenchmarks [4] suggest evaluating selective repetition for energy measurements.

Previous work has varied request load and architecture in microservices [5]. Recent workload-aware refactoring research reports changes in energy-impact classifications across workloads [6]. EnergyTrackr already supports commit-level energy analysis [7]. We focus on how measurement duration, a fixed software intervention and the cost of a decision interact in a running service. We make no claim of novelty for adaptive stopping itself.

### How the design evolved

| Study | Evidence used for the next design | Constraint on interpretation |
| --- | --- | --- |
| November pilot | 32 baseline runs at 15–120 s showed that the least variable duration depended on the energy metric. | No real regression variant. |
| December adaptive study | A 300 s reference window had 0.60 times the J/checkout coefficient of variation at 120 s. Its block interval was 0.37–0.94. | A different threshold and 5 s sampling prevent direct comparison. |
| First 1 Hz study | At 80 s the larger session gave 4/53 alerts on the smaller intervention and 30/34 on the larger one. Four smaller-intervention alerts remained at 100 s. | Shorter windows were prefixes of 100 s traces. |
| Fresh 45 s follow-up | Conditional checking gave 0/39 and 28/30 respectively. A post hoc 30 s prefix gave 0/39 and 26/30. | The candidate durations needed independent runs. |

These observations informed the present choices. No earlier observation contributes to a new confidence interval. The 30 s challenger was the shortest tested conditional prefix that met both point targets through 45 s. The 45 s comparator had fresh evidence and a plausible cost advantage over mandatory repetition. The 1 Hz interval remained fixed, so the study cannot estimate the impact of sampling frequency.

### What the threshold means

The operational rule flags a measured increase strictly above 5%. Our design targets at least 80% detection for an above-threshold control and at most 5% alerts on a below-threshold control. An unchanged control tests a separate false-alarm question. For continuous, symmetric error around exactly 5%, about half of estimates cross the threshold. Demanding 80% detection at that exact boundary would require a different decision rule.

## 2. Experiment and analysis

**Setting.** A dedicated Intel Core i7-6700 host ran one MicroK8s node with 11 Online Boutique services and a co-located Locust driver. Each closed-loop shopper browsed a product, added it to the cart, viewed the cart and checked out. The driver verified response content. We held the workload seed, 15 s loaded warm-up and 11 s loaded guard constant. One and three shoppers passed independent smoke checks. Five reached 79.5% peak CPU, above the 75% eligibility limit. Concurrency changes the request rate as well as utilization.

**Choice of unit.** A fixed number of users completes fewer orders if each order takes longer. Total joules in a fixed window can fall even as the energy to deliver a given number of orders rises. We therefore define a useful unit as one successful checkout. Failed requests, throughput and latency are tracked separately. This choice assumes equivalent shopping journeys and output quality.

**Measurement.** We interpolated the summed Kepler active and idle CPU-package energy counters at the exact measurement boundaries and divided their difference by successful checkouts completed in that interval. A second 1 Hz reader logged the Linux powercap counter [8] throughout the session, including overheads and counter wraps. The two paths observe the same package. Generator, monitoring and background work share that boundary. These values cannot identify wall-plug or application-only energy.

**Controls.** The instrumented checkout handler computes K additional SHA-256 hashes of a fixed 4 KiB buffer per order. The reference and sham use K = 0. The smaller and larger changes retain K = 139 and 176 from the earlier calibration. Each activation required a fresh acknowledgement, valid lease and verified operation counts. Four balanced, independent 60 s pairs characterized each nonzero K at each load before validation. We froze the amounts of work to test transfer and report uncertainty around their measured effects.

**Randomization.** Each of six time blocks comprised four matched sets. Within a set, all four load × duration cells ran in randomized sequence with the same K and first-pair order. Each cell used four fresh runs in ABBA or BAAB order. A denotes reference and B denotes the assigned candidate. Each cell received six sham, nine smaller and nine larger decisions. The time budget determined these counts. There was no effect-based stopping.

**Why these decisions.** The 4% recheck level was selected before the previous follow-up as the lower edge of a one-percentage-point region around the 5% cutoff. It is an engineering choice with no significance-test interpretation. Reversing order equalizes each version’s mean position within a four-run decision and cancels linear drift on the log scale under an additive time trend. It cannot remove abrupt interference.

**Inference.** We used the log of the candidate/reference J-per-checkout ratio, averaged logs within repeated decisions and back-transformed to percentage changes. Characterization intervals use Student’s t on four log ratios. Alert rates use exact two-sided 95% binomial intervals [9]. We resampled the six whole blocks together 20,000 times for matched contrasts, preserving order, dose and shared policy observations. The seed was 20261217. With six blocks and possible serial dependence, intervals are descriptive. No requests, samples or policy replays count as additional trials.

## 3. Workload changed the observed regression

![Calibration and complete repeated effects by workload and measurement duration](research/transfer/study-2026-12-16/study/figures/transfer.png)

*Figure 1. Horizontal bars show 95% t intervals from the separate 60 s characterization. Small dots are individual four-run decisions. Diamonds mark geometric means. The vertical line is the 5% alert threshold.*

| Shoppers | Extra hashes | 60 s characterization, 95% interval | 30 s validation | 45 s validation |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 139 | 3.77% [2.61, 4.95] | 3.51% | 3.44% |
| 1 | 176 | 4.79% [3.04, 6.56] | 4.62% | 4.38% |
| 3 | 139 | 4.13% [3.68, 4.59] | 4.35% | 3.95% |
| 3 | 176 | 5.15% [4.81, 5.48] | 4.90% | 5.15% |

The higher dose crossed the threshold in the three-shopper characterization point estimate only. Both higher-dose intervals include 5%. Thus the single-shopper workload lacks an independently calibrated positive, and even the three-shopper positive is uncertain. We retain the dose labels and report alert probabilities. Validation means use both pairs regardless of the early-exit rule.

Across durations, moving from one to three shoppers increased the relative effect by 0.65 log percentage points for K = 139 (block interval 0.39–0.89) and 0.50 for K = 176 (0.14–0.79). These are differences between mean natural log ratios multiplied by 100. Leaving out one block at a time kept both estimates positive. For K = 176 the duration-by-load interaction was 0.47 log points (0.13–1.17). The corresponding smaller-dose interval included zero. These pointwise contrasts warrant replication.

**Why watts alone are misleading.** At 45 s, K = 176 with one shopper reduced package power by 0.99% and throughput by 5.14%. The quotient of power and successful throughput therefore rose by 4.38%. With three shoppers power rose by 2.51% and throughput fell by 2.51%, yielding 5.15% more energy per checkout. Closed-loop backpressure can change both factors. This experiment cannot isolate the generator’s contribution.

## 4. Duration and alert reliability

**Single** uses the first pair. **Always repeat** averages both pair log ratios. **Conditional** stops with no alert at or below a 4% first increase and otherwise applies the same two-pair calculation. The second pair reverses execution order. A required invalid pair would produce no decision. We executed every pair, so early stopping is a replay.

![Conditional alert probabilities by load, dose and duration](research/transfer/study-2026-12-16/study/figures/alerts.png)

*Figure 2. Counts and exact 95% intervals for the conditional policy. K is the amount of injected work. The true percentage change is uncertain.*

| Users | Seconds | Reference J/order | Reference CV | K = 139 alerts | K = 176 alerts, 95% interval |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 30 | 1.104 | 0.713% | 0/9 | 2/9 [2.8%, 60.0%] |
| 1 | 45 | 1.106 | 0.666% | 0/9 | 0/9 [0%, 33.6%] |
| 3 | 30 | 0.702 | 0.483% | 1/9 | 3/9 [7.5%, 70.1%] |
| 3 | 45 | 0.703 | 0.681% | 0/9 | 5/9 [21.2%, 86.3%] |

CV is the sample standard deviation divided by the mean across 48 reference arms per cell. Longer measurements reduced CV slightly at one shopper and increased it at three. No sham alerted in any cell, but 0/6 allows an upper limit of 45.9%. No cell established both reliability criteria.

The first pair alone alerted on 3/9 and 1/9 larger changes at one shopper for 30 s and 45 s respectively. At three shoppers the corresponding counts were 1/9 and 5/9. No smaller-dose or sham case triggered the single-pair rule. The always-repeat and conditional counts were identical within every cell. Across the four cells, the first pair and the conditional rule disagreed on 11 of 96 decisions.

At three shoppers the 45-minus-30 difference in larger-dose alert rates was +22.2 percentage points with a block interval of −22.2 to +75.0. With one shopper it was −22.2 points (−50.0 to 0). The intervals do not establish that one duration improves detection. At three shoppers and 45 s, single and conditional each flagged five larger changes. They agreed on only two of those five. Repetition removed three alerts and created three others. Counting only total alerts conceals this instability.

## 5. The price of repetition

![Full package energy and wall time by workload, duration and policy](research/transfer/study-2026-12-16/study/figures/costs.png)

*Figure 3. Means per decision over the experimental mixture of six shams and nine changes at each dose per cell. Conditional cost sums only the pairs its rule would have required.*

| Users | Seconds | Repeated | Single kJ | Always kJ | Conditional kJ | Conditional wall time |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 30 | 8/24 | 3.59 | 7.15 | 4.77 | 156 s |
| 1 | 45 | 8/24 | 4.53 | 9.04 | 6.03 | 196 s |
| 3 | 30 | 13/24 | 4.92 | 9.82 | 7.58 | 181 s |
| 3 | 45 | 15/24 | 6.22 | 12.42 | 10.11 | 240 s |

The conditional rule agreed with mandatory repetition on all 96 classifications while avoiding 52 second pairs. Its estimated savings were 33.3% at one shopper for both durations, 22.8% at three shoppers for 30 s and 18.6% at three shoppers for 45 s. Agreement in this sample cannot rule out a missed alert after a future early exit. Real early exits also change the next run's thermal and cache history.

Increasing the measurement window from 30 to 45 s added 1.26 kJ per conditional decision at one shopper (block interval 0.64–1.88 kJ) and 2.52 kJ at three (1.64–3.25 kJ). The difference between those cost increments was 1.26 kJ (−0.02 to 2.31 kJ). The workload changes the number of repeats as well as mean power.

**Cost boundary.** Direct counter deltas cover selection, readiness, activation, driver startup, warm-up, measurement, guard and collector checks within each pair. The totals exclude small between-pair gaps, real revision builds and rollout, queueing, human triage and offline analysis. The validation period itself cost 922.6 kJ over 7.06 hours, including all second pairs. Characterization added 104.2 kJ. Both setup traces together with collection recorded 1.045 MJ, about 0.290 CPU-package kWh. Replay savings were not realized during the experiment.

## 6. When does a check recover its energy?

Following cost-benefit reasoning for continuous software engineering [10], we equate expected avoided energy per change with the energy spent on its test. Let C be expected test joules including rechecks, p regression prevalence, q detection probability, f the fraction of detected regressions fixed before exposure, E baseline production J per affected operation and r the fractional increase avoided. The required lifetime volume per avoidable regression is

**N = C / (p × q × f × E × r).**

Zero expected benefit gives no finite payback. If the experiment lacks an independently characterized positive, q is unidentified and we withhold the estimate. That applies to one shopper. For three shoppers we illustrate the model using the uncertain calibration point r = 5.146%, local E = 0.703 J/checkout and the observed K = 176 alert fraction as a proxy for q. These are scenario inputs. We did not observe production electricity, traffic, prevalence or engineering response.

![Detection sensitivity of the energy break-even model](research/transfer/study-2026-12-16/study/figures/payback.png)

*Figure 4. Three shoppers, 1% prevalence, half fixed, other changes resembling shams. Bars vary q over its exact interval while holding other inputs fixed. M denotes millions and B billions. The ranges show sensitivity to detection alone.*

At 30 s, conditional checking costs 4.93 kJ per change in this case mix with a modeled break-even of 81.8 million checkouts. At 45 s, 6.22 kJ corresponds to 61.9 million. The ranges from detection uncertainty alone are 38.9–364.2 million and 39.9–162.2 million. Single 45 s has the same observed larger-dose alert count and marginally lower modeled cost. No policy is certified reliable.

In an exploratory incremental comparison, the extra 1.29 kJ for conditional 45 s would be recovered after 32.1 million checkouts if the two extra alerts in nine cases represented a lasting detection benefit. The block interval includes zero benefit. If the advantage vanishes, extra testing buys no energy payback. When all other changes resemble K = 139, incremental break-even rises to 80.9 million. At 0.1% versus 5% prevalence, conditional 45 s alone ranges from 613.5 million to 12.9 million with sham negatives. Doubling the fix fraction halves each volume.

## 7. Reproducibility and threats to validity

**Replication across sessions.** The previous 45 s study at three shoppers observed 28/30 larger-dose alerts and an average increase of 5.237%. This session observed 5/9 at 5.149%. Both results are plausible for changes close to the decision boundary. The achieved effect, workload sequence, competing background activity and date can all matter. The earlier campaign tested only three shoppers. This one alternates workloads within randomized sets. Comparisons across dates therefore describe transfer of the earlier result, and cannot isolate a single cause. We withdraw any implication that 45 s is a validated default.

**Standalone versus truncated runs.** After the primary analysis we reran the conditional rule on 30 s prefixes of the new 45 s traces. At three shoppers K = 176 produced 7/9 alerts on the prefixes and 3/9 on separate 30 s jobs. Six matched cases disagreed. These were different physical runs. Sampling variation and temporal placement can contribute, and the discrepancy does not prove that truncation systematically biases estimates. It illustrates the risk of selecting and evaluating on the same traces.

**Telemetry.** The native counters had at most a 2 s gap. The direct logger's maximum gap was 1.003 s. Median absolute full-window energy disagreement was 0.020%, with a maximum of 0.171%. Replaying both stages on the direct reader changed one repeat decision and one final alert among 96. In the latter, the primary combined result was +5.001%. We retained the registered measurement path. No new package throttle was recorded. Three-shopper reference energy correlated with observation order (Spearman ρ = 0.39 at 30 s and 0.49 at 45 s). Blocking reduces exposure to drift without eliminating it.

**Scope of the intervention.** Additional hashing imposes CPU work in a particular handler. It does not characterize I/O stalls, memory pressure, cache invalidation or a real rollout. A sham here changes no software and the sample deliberately overrepresents difficult cases. Neither the observed sham rate nor the study mixture estimates the prevalence of false alarms in production. No post hoc outlier removal or relabeling was used.

**Integrity and departures.** The first startup passed smoke and stopped before intervention because the journal received duplicate timestamp fields. Restoration succeeded. A timestamp fix and full dry run preceded a new isolated setup with byte-identical plans and the original deadline. All 32 characterization arms, two instrumented parity runs and 384 validation arms passed. Validation comprised 3,183,977 requests, zero failures and 636,797 successful checkouts. One journey tally exceeded the timed count by one at cutoff. We used the timed completions. No arms were replayed or removed.

Collection ended at 07:59:18 CET on 17 December. Both original specifications, all 11 service image identities, a synthetic checkout and the healthy 5 s Kepler scrape were verified after restoration. The initial setup records are retained. The public artifacts exclude private deployment snapshots and live credentials.

## 8. Implications for CI and the next experiment

**A configuration is defensible only within the conditions under which it was validated.** The three-shopper workload used about 36% fewer package joules per reference checkout than one shopper while costing more per timed benchmark. The larger intervention even lowered watts at one shopper. A lower per-test bill, a lower coefficient of variation and a lower modeled break-even volume answer different questions.

A reusable CI procedure can accept verified reference and candidate work counts, counter deltas, execution order, context identity, reliability limits and cost budgets. A workload adapter must define a successful unit, preserve input semantics, verify the revision, check telemetry and restore the service. In this implementation those responsibilities are tied to the Online Boutique journey, its Go checkout intervention, a single package and 11 Kubernetes pods. The scorer can travel. The evidence supporting its settings must be established again.

We recommend an advisory result with three possible interpretations. A threshold crossing requests investigation. A clean observation provides evidence under the measured profile. Missing data, changed profiles or insufficient calibration require an inconclusive result. Neither 30 nor 45 s qualifies for automated merge blocking on this evidence.

### Next study

1. **Separate calibration from transfer.** Keep K = 176 as a fixed-work comparison. Independently calibrate controls near +4% and +6% at each load, using fresh longer reference measurements and an explicit uncertainty criterion. If the control interval crosses 5%, record unresolved calibration before scoring reliability.
2. **Validate once on independent days.** Compare true 30 and 45 s jobs with randomized load, actual conditional stopping and a prespecified subset of complete reverse pairs. Preserve shams. Fix the permissible error rates, cost objective, treatment of invalids and maximum budget before looking at outcomes. Even zero alerts require 72 independent negatives to place a two-sided exact 95% upper limit below 5%. Allow for clustering and multiple comparisons.
3. **Test external validity.** After establishing distinguishable controls, transfer the procedure to a second application and to real revisions with different CPU and I/O profiles. Measure the cost of recalibration, revision switching and abstention. Use production exposure and fix data to test whether the calibration expense is justified.

The immediate priority is the first step. Without distinguishable controls, a failed detection can reflect an intervention that never exceeded the target in that operating condition. Additional duration sweeps would leave that ambiguity unresolved.

## References and artifacts

[1] Danglot et al. (2021). [Can We Spot Energy Regressions using Developers Tests?](https://arxiv.org/abs/2108.05691) Research proposal.

[2] Ardito et al. (2019). [Methodological Guidelines for Measuring Energy Consumption of Software Applications](https://doi.org/10.1155/2019/5284645). Scientific Programming.

[3] Kalibera and Jones (2013). [Rigorous Benchmarking in Reasonable Time](https://kar.kent.ac.uk/33611/45/p63-kaliber.pdf). ISMM.

[4] Laaber et al. (2020). [Dynamically Reconfiguring Software Microbenchmarks](https://www.ifi.uzh.ch/dam/jcr%3A2e51ad81-856f-4629-a6e2-67d382d337c2/fse20_author-version.pdf). ESEC/FSE.

[5] Zhao et al. (2025). [How Does Microservice Granularity Impact Energy Consumption and Performance?](https://arxiv.org/abs/2502.00482) ICSA.

[6] Wang et al. (2026). [Understanding the Energy Impact of Software Refactoring](https://arxiv.org/abs/2608.06620). Preprint.

[7] [EnergyTrackr, a modular energy regressions detection tool](https://snail.info.unamur.be/publication/bechet-2026/). SNAIL research group.

[8] Linux kernel documentation. [Power capping framework](https://www.kernel.org/doc/html/latest/power/powercap/powercap.html).

[9] NIST. [Exact binomial confidence limits](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbici.htm).

[10] [Towards cost-benefit evaluation for continuous software engineering activities](https://link.springer.com/article/10.1007/s10664-022-10191-w). Empirical Software Engineering.

### Research record

[Registered design](research/transfer/PROTOCOL.md) · [Next experiment](research/transfer/NEXT.md) · [Reproduction guide](research/transfer/REPRODUCE.md) · [Data and checksums](research/transfer/study-2026-12-16/) · [Previous 1 Hz study](research/duration/study-2026-12-15/REPORT.md) · [November research questions](docs/POSTER.md)

The study branch is `codex/workload-transfer-2026-12-16` in [marten-ti/sustainable_computing](https://github.com/marten-ti/sustainable_computing). The design was frozen in `0fdd17b` and the corrected runner in `30e92ef`. Earlier measurements remain in their own study directories.
