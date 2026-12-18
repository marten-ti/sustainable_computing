# How long should a 5% energy regression check run?

**A workload-controlled study of benchmark duration, calibration and energy break-even**

Research manuscript · 18 December 2026 · Online Boutique on a single Linux host

## Abstract

A code change chosen to test a 5% energy alert may itself fall below the cutoff. This ambiguity complicates comparisons of short benchmarks. We asked whether 30 or 45 seconds per run could support a 5% alert threshold at a defensible energy cost. We measured CPU-package joules per successful checkout at 1 Hz with one or three closed-loop shoppers.

In 96 randomized four-run decisions, the same CPU intervention at three shoppers triggered 3/9 alerts at 30 seconds and 5/9 at 45 seconds. Only four matched cases disagreed. Independent estimates of the intervention’s effect spanned the threshold at both loads. These counts therefore describe alerts on specified code, with uncertain sensitivity to a true above-threshold regression.

We fixed workload-specific controls targeting +4% and +6%. In 288 overnight runs only the three-shopper profile met both calibration criteria, at +4.05% and +6.11%. In 144 fresh daytime runs the estimates rose to +4.47% and +6.65%. The latter exceeded the 6.50% limit. We withheld all new short tests as planned. The energy of the matched reference changed more across sessions than that of the modified code.

In 24 additional runs on unchanged software, energy per order was higher around each of four scheduled monitoring events. The mean adjusted increase was 1.51% (descriptive 95% interval −0.35% to +3.41%). None of the twelve pairs crossed 5%.

**Neither duration is validated for blocking a merge.** Benchmark cost is measurable. Estimating payback also requires credible alert probabilities for the deployed workload.

### Questions

**RQ1.** How much evidence supports a difference in alert reliability between standalone 30 and 45 second tests?

**RQ2.** How well do calibrated changes on either side of 5% reproduce across workloads and sessions?

**RQ3.** How do workload, repetition and calibration change the energy needed to recover the cost of a CI check?

## 1. What would count as a reliable check?

The operational rule flags a measured increase **strictly above 5%**. The design goals are at most 5% alerts on a control near +4% and at least 80% alerts on one near +6%. We separately track alerts on unchanged software. We require the relevant confidence limits to clear both error budgets before recommending a blocking check. The threshold and budgets are engineering choices. A team facing different consequences for missed regressions and false alarms would need different limits.

For a continuous estimate with symmetric error centered at exactly 5%, the probability of exceeding 5% is one half. That argument applies to a fixed estimator. A conditional repeat has an additional selection step. Demonstrating a change relative to zero, estimating its magnitude and deciding whether it exceeds a practical threshold are three different questions.

### Prior work and contribution

Developer tests have been proposed as workloads for energy regression testing [1]. Measurement guidance emphasizes operating conditions and replication [2, 3]. Dynamic stopping has been studied for performance microbenchmarks [4]. Service load, system scale and software revisions affect energy measurements [5, 6], and EnergyTrackr supports analysis across commits [7]. We study a narrower question. Can the size of a control change be trusted when comparing benchmark durations and their energy cost on a running service?

### How the evidence accumulated

| Stage | What we learned | What remained unresolved |
| --- | --- | --- |
| November pilot | In 32 baseline runs the least variable duration depended on the metric. | No controlled regression. |
| Adaptive study | At 5 s sampling, the 300 s to 120 s ratio of reference J/order coefficients of variation was 0.60, with a block interval of 0.37–0.94. | Different threshold and instrumentation schedule. |
| First 1 Hz study | At 80 s the larger session gave 4/53 smaller-dose and 30/34 larger-dose alerts. Four smaller-dose alerts remained at 100 s. | Shorter windows came from 100 s traces. |
| Independent 45 s study | Conditional repetition flagged 0/39 valid smaller and 28/30 larger changes. A post hoc 30 s prefix gave 0/39 and 26/30. | The candidate durations needed separate executions. |

We chose 45 s as a feasible intermediate duration and 30 s as the shortest promising conditional prefix through 45 s. These were data-informed candidates. Fresh standalone comparisons and two subsequent calibration sessions supply the principal evidence below. We do not pool sessions for inference.

## 2. System, intervention and measurement

**Test environment.** An Intel Core i7-6700 host with a single CPU package ran Debian, one MicroK8s node, 11 Online Boutique deployments with one replica each, monitoring and a co-located Locust driver. The CPU governor was powersave. Stock smoke checks required zero failures, peak CPU at most 75% and p95 request latency below 100 ms. One and three shoppers passed in the standalone study and both calibration sessions. Five exceeded the CPU ceiling each time. Each shopper repeatedly visited the home and product pages, added one item, viewed the cart and checked out. The driver checked response status and content. We held the product-selection seed at 20261119 with no think time. Users began their next journey on completion, so arrival rate changed with service time [8].

**Unit of work.** For a run, divide the package energy over the timed interval by the number of successful checkout callbacks in that same half-open interval. Equivalently, divide mean package watts by successful orders per second. Fixed-duration energy alone can reward a slower service for doing less work. This metric assumes comparable output and shopping journeys. A fixed seed specifies input streams, while the number of products drawn can change. Journeys already in flight at either edge can contribute partial work.

**Instrument.** The instrumented Go checkout handler performed K additional SHA-256 operations on a fixed 4 KiB buffer per order. Both versions ran the same instrumented build. The reference and unchanged candidate used K = 0. We checked activation, expiry, invocation and operation counts and consumption of the digest. A successful shopping transaction and a zero-dose smoke test establish basic function. They cannot establish energy parity with an uninstrumented binary or model a real deployment. We kept both the seed and the warm-up fixed for comparability. Neither was independently optimized.

**Measurement boundary.** After a 15 s loaded warm-up we measured a fixed interval and maintained load for another 11 s so interpolation at the cutoff would not straddle shutdown. We interpolated the sum of Kepler active and idle package counters at both endpoints. Native scrapes had to bracket the window, be synchronized, monotone and at least 95% complete with no gap over 2.1 s. The interval was fixed at 1 s in these comparisons. We did not test the effect of sampling frequency.

A direct Linux powercap reader recorded the same physical package every second, including setup and recovery [9, 10]. We corrected wraps using the reported counter range. Agreement checks timing and extraction. Both readers include the driver, monitoring and background work and share hardware measurement error. They cannot establish application-only energy, wall electricity or carbon savings.

**Effect estimation.** We calculated the natural log of candidate J/order divided by reference J/order, regardless of order. We averaged log ratios and reported 100 × (exp(mean) − 1). A log point denotes 100 times a natural-log difference. No request, scrape or reused prefix counts as an independent trial.

## 3. Standalone duration comparison

We ran six chronological blocks, each containing four matched sets. Within a set the same intervention and initial order applied to four randomly ordered combinations of load and duration. Each combination ran four fresh arms in ABBA or BAAB order. A denotes reference and B the assigned candidate. Reversing the second pair balances nominal positions against a linear trend. Abrupt interference and unequal spacing can still matter. The time budget set the sample size. The 384 validation arms yielded 96 decisions, with six shams and nine cases per nonzero K for each combination.

**Single** uses the first pair. **Always repeat** averages both pair log ratios. **Conditional** stops with no alert if the first increase is at most 4%. Otherwise it applies the two-pair rule. Missing required data yield no decision. The 4% boundary was fixed before the earlier follow-up as a one-point margin below 5%. It has no significance-test interpretation. We collected every pair and replayed the policies.

![Matched two-pair effects for each standalone duration, by load](research/validity/study-2026-12-17/study/figures/matched.png)

*Figure 1. Each line connects two separate four-run decisions on K = 176 within one matched set. Blue lines cross the 5% boundary. Mandatory and conditional classifications coincided in this session. The plot uses all pairs to avoid selection by the first measurement.*

| Users | Seconds | Ref. J/order | Ref. CV | K = 139 alerts | K = 176 alerts, 95% limits |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 30 | 1.104 | 0.713% | 0/9 | 2/9 [2.8%, 60.0%] |
| 1 | 45 | 1.106 | 0.666% | 0/9 | 0/9 [0%, 33.6%] |
| 3 | 30 | 0.702 | 0.483% | 1/9 | 3/9 [7.5%, 70.1%] |
| 3 | 45 | 0.703 | 0.681% | 0/9 | 5/9 [21.2%, 86.3%] |

CV is the sample standard deviation divided by the mean across 48 reference runs per cell. Exact binomial limits assume independent decisions [11]. No sham alerted, but 0/6 permits an upper limit of 45.9% in each cell. The lower reference CV at three shoppers and 30 s did not imply more alerts.

## 4. What the duration comparison can establish

**Four informative disagreements.** At three shoppers and K = 176, both durations alerted twice and neither alerted three times. Only 45 s alerted in three cases and only 30 s alerted in one. The difference was +22.2 percentage points with a descriptive block interval of −22.2 to +75.0. At one shopper the difference was −22.2 points (−50.0 to 0). An exploratory exact conditional McNemar check gives p = 0.625 for the three-versus-one split, assuming independent exchangeable discordances [12]. This discrete test has little power. We cannot infer equivalence.

**Replication.** The previous 45 s session at three shoppers yielded 28/30 conditional alerts for K = 176. The new session yielded 5/9. Across complete repeated estimates the geometric effects were 5.237% and 5.149%, with standard deviations of 0.175 and 0.250 log points. Fourteen of 30 and five of nine lay within 0.25 percentage points of the cutoff. Changing the date, workload sequence and background activity together prevents a causal explanation for the difference.

As a further check, 30 s prefixes of the new 45 s runs flagged 7/9 larger changes at three shoppers, versus 3/9 on standalone 30 s runs. Six matched cases disagreed. These were different physical runs. This comparison cannot isolate systematic truncation bias.

**Can K = 176 supply a known positive?** Before standalone validation we characterized each nonzero dose using four fresh, order-balanced 60 s pairs at each load. The table shows two-sided 95% t intervals on log ratios, back-transformed, alongside complete two-pair validation means.

| Users | Hashes | 60 s characterization | 30 s validation | 45 s validation |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 139 | 3.77% [2.61, 4.95] | 3.51% | 3.44% |
| 1 | 176 | 4.79% [3.04, 6.56] | 4.62% | 4.38% |
| 3 | 139 | 4.13% [3.68, 4.59] | 4.35% | 3.95% |
| 3 | 176 | 5.15% [4.81, 5.48] | 4.90% | 5.15% |

Both K = 176 intervals span the cutoff. Alert counts cannot identify sensitivity to a known +6% change. At 45 s and one shopper the larger dose lowered watts by 0.99% and throughput by 5.14%. At three shoppers watts rose 2.51% and throughput fell 2.51%. The quotient rose in both cases.

**Sensitivity to analysis.** The registered analysis resampled six blocks together 20,000 times, weighting matched sets equally. For K = 176, the estimated load difference was 0.50 log points (0.14–0.79) and the duration-by-load interaction was 0.47 (0.13–1.17). Giving each block equal weight and using t intervals instead yielded 0.45 (−0.05 to 0.95) and 0.65 (−0.25 to 1.55). This post hoc check changes both weighting and interval method. We treat the interaction as exploratory.

## 5. A prospective test of the controls

The intended positive control was too close to the threshold to resolve the reliability question. We therefore spent a separate night on calibration. The [protocol, full schedule and collection code](https://github.com/marten-ti/sustainable_computing/commit/87c85c62a3a749fe7aa66cefcc3ca223735713a7) were published before the first run. This was a timestamped repository commitment, without independent registry review.

### Predict a dose, then freeze it

Using only the previous 60 s characterization, we estimated a separate slope for each load. Let m(K) be the mean log ratio for K hashes. We fitted a line through zero with slope [139 × m(139) + 176 × m(176)] / [139² + 176²]. Identical work at zero motivates the origin. We rounded log(1 + target) divided by this slope to the nearest integer. The two observed doses cannot verify linearity. Both upper predictions extrapolate. No holdout result entered this calculation.

We assigned K = 148 and 219 at one shopper, and 136 and 203 at three. We also retained a common K = 176 comparison and separate shams. The 60 s duration preserves the development measurement definition. Calibration at 60 s does not establish that the same effect holds at 30 or 45 s.

### Design and primary criterion

Twelve time blocks each contained eight randomly ordered groups, one per profile and dose. Lower and upper targets received two reversed pairs per group. Common-dose and sham groups received one pair each. Initial order was balanced six each way per combination. The plan gave 144 pairs, including 24 pairs per target and profile. At an assumed pair SD of 1.05 log points, independent pairs would give a simultaneous half-width around 0.64 log points. The budget limits replication at the level of nights.

Each target contributes **one mean log ratio per block**. We required at least ten complete blocks and used Student’s t with block degrees of freedom. Four two-sided 98.75% intervals give at least 95% simultaneous coverage under valid marginal assumptions by Bonferroni’s inequality [13]. This adjustment does not correct for temporal dependence or skew.

The lower interval must lie strictly inside (3%, 5%) and the upper inside (5%, 7%). The mean estimate must also lie within 0.5 percentage points of its intended target. This keeps estimates near the chosen challenge and excludes effects more than twice the intended distance from the cutoff. The mean tolerance is a screening rule. It does not show that the entire uncertainty interval falls within half a point. Both targets must pass for a profile.

## 6. Overnight calibration by workload

![Individual blocks and simultaneous intervals for the four controls](research/validity/study-2026-12-17/study/figures/controls.png)

*Figure 2. Dots show all block effects. Diamonds and squares show geometric changes with Bonferroni-adjusted intervals for the primary and adjacent-block analyses respectively. Shading marks allowed point estimates. Intervals must stay within 3–5% or 5–7%. The dashed line marks 5%.*

| Users | K | Estimate and primary interval | Target | Primary result |
| ---: | ---: | ---: | ---: | --- |
| 1 | 148 | 3.910% [3.691, 4.131] | 4% | Pass |
| 1 | 219 | 5.376% [5.038, 5.715] | 6% | Mean too low |
| 3 | 136 | 4.051% [3.871, 4.232] | 4% | Pass |
| 3 | 203 | 6.114% [5.414, 6.818] | 6% | Pass |

**Threshold side and target fidelity differ.** All four primary intervals lay on the intended side of 5%. At one shopper the upper estimate missed the 5.5% minimum by 0.124 percentage points. At three shoppers both controls qualified in the primary analysis. These are session means. In individual blocks the upper change exceeded 5% in 9/12 and 12/12 cases respectively. Those are calibration observations, without a separate reliability test.

**Robustness.** Using direct package energy preserved every primary classification. Combining consecutive blocks into six pairs kept the three-shopper upper mean at 6.114% but changed its interval to 5.186–7.049%, failing the upper limit. The reduced degrees of freedom alone can widen intervals. This check does not establish autocorrelation. Omitting one block at a time gave upper point estimates of 5.329–5.425% at one shopper and 5.891–6.192% at three. One large observation contributed to the width of the latter interval.

**Common dose.** At K = 176, the one-shopper effect was 4.31% (pointwise 95% interval 3.76–4.85%). Three shoppers gave 5.11% (4.91–5.32%). The matched difference was 0.77 log points (0.13–1.41), positive in 9/12 blocks. The overnight data leave the three-shopper effect of this fixed change uncertain relative to 5%.

## 7. The daytime calibration did not pass

We repeated the three-shopper protocol on the same host later on 18 December. A new random order covered 12 blocks of 12 runs each at 60 s and 1 Hz. We retained the two reversed pairs per target, unchanged and common-dose pairs, minimum ten complete blocks and 98.75% intervals. We froze the same point and interval criteria before collection. We evaluated both targets once, after calibration. Each had to pass before short jobs could run.

![Overnight and daytime effects at each dose with the limits for calibration](research/replication/study-2026-12-18/study/figures/replication.png)

*Figure 3. Small dots show the twelve block estimates per session and dose. Larger markers and lines give geometric changes and 98.75% intervals. The shaded region is the permitted range for the mean estimate. The dashed line marks the 5% alert threshold. Axis ranges differ.*

**Decision.** K = 136 gave +4.472% (4.098–4.847%). K = 203 gave +6.645% (6.353–6.938%). Both intervals met their limits. The upper estimate missed the 6.50% ceiling by 0.145 percentage points. The pointwise 95% interval of 6.429–6.861% includes 6.50%. This decision leaves open whether the true effect exceeds the ceiling. **No 30 or 45 s validation ran.**

The direct reader gave +6.643%. Every single-block omission left the upper estimate above 6.50% (6.594–6.681%). Adjacent blocks yielded 6.177–7.115%. The lower estimate was more fragile, ranging from 4.399% to 4.551% across omissions. Unchanged calibration pairs averaged +0.028% (95% interval −0.168% to +0.224%). None of twelve crossed 5%.

**Exploratory decomposition.** At K = 203 the matched reference fell from 0.70506 to 0.70118 J/order (−0.550%), while the candidate fell from 0.74816 to 0.74777 (−0.052%). This raised the ratio by 0.531 percentage points. Reference CV was only 0.393% during daytime. Within-session precision coexisted with a shift in the reference between sessions. Time, removal of interleaved one-shopper work and scheduled breaks changed together.

## 8. A competing explanation for large effects

The largest three-shopper upper-control block showed an **8.59%** increase. Its second candidate began at 05:00:01.157 UTC. Prometheus began writing a database block 0.33 s later. Its log shows checkpoint completion and two compactions by 05:00:23.814. Package power rose to 45.03 W and throughput fell to 57.43 orders/s in this arm. The two readers agreed within 0.004%. We retained the observation and investigated timing after seeing it.

![Package energy deviations and the monitoring process during one unusually high block](research/validity/study-2026-12-17/study/figures/maintenance.png)

*Figure 4. Exploratory analysis. Each dot in A is a valid physical run. The horizontal axis uses Kepler’s estimated share of power for the Prometheus pod. The vertical axis uses the direct counter. In B, candidate runs had identical K and load. The second overlapped maintenance.*

Prometheus stores samples in two-hour blocks and compacts them [14]. We joined 33 logged maintenance episodes to all 1,329 valid full runs across five 1 Hz sessions. An episode spans the block-write start through the last checkpoint or compaction message in the following minute. This interval approximates activity. For each run we compared J/order with the median for its session, stage, users, duration and actual K. We used one full window per run, excluding six failed arms with no valid measurement.

Thirteen runs overlapped maintenance. **All five** overlapping a compaction episode ranked highest in their respective groups of 24–78 observations on both readers. Their median excess was 3.84% on Kepler and 3.82% on powercap. The eight other overlaps had a median Kepler excess of 0.80%. Shifting all episodes one hour later yielded 14 overlaps, none highest. All 13 actual overlaps were at three shoppers. These were also the 13 windows with the highest average power attributed to the Prometheus pod.

These are post hoc associations. Clock time and other processes could explain part of the pattern. Pod attribution and package readings share a physical source. No overlap occurred in the nine larger-dose three-shopper 45 s cases in the standalone study. This observation cannot explain that replication gap. We neither subtracted estimated monitoring power nor removed affected cases.

## 9. Scheduled tests on unchanged software

Before the daytime session we selected four expected Prometheus writes. We scheduled a pair of 60 s runs at each event and one pair four minutes before and after it. Both arms used K = 0. We randomly assigned the four combinations of targeted role and position once each across events, holding them fixed within each triplet. We subtracted the mean log target/partner ratio of the two neighboring pairs from the central log ratio. The unit is one event.

![Four prescheduled unchanged-software comparisons and adjusted effects](research/replication/study-2026-12-18/study/figures/scheduled.png)

*Figure 5. A shows each pair oriented toward its assigned exposure, with dotted lines for geometric means of the flanks. B gives the adjusted event contrasts. Dark marks use the same physical package through Linux powercap. The orange event was the only one with compaction.*

We completed all twelve assigned pairs. The four central targets overlapped logged maintenance for 5.1–12.9 s. No partner, flank or daytime calibration run overlapped these episodes. All four adjusted effects were positive, averaging **+1.51%** (descriptive 95% t interval −0.35 to +3.41%, three degrees of freedom). The direct estimate was +1.50%. Mean package power rose 0.41% and throughput fell 1.09%. Throughput fell at every event.

The largest effect occurred at 11:00 UTC. Maintenance coincided with the reference, so the assigned candidate appeared 3.13% cheaper. The adjusted target effect was +3.16%. None of twelve assigned pairs exceeded +5%. The direction of a comparison depends on which role encounters the event.

We randomized labels and positions. Maintenance times were fixed and other processes could coincide. The final two triplets followed longer idle gaps. Four events on one host, including one compaction, give limited evidence about ordinary CI and cannot establish causation or a false-alert rate.

## 10. The energy cost of a decision

![Package energy and elapsed time by duration, workload and policy](research/transfer/study-2026-12-16/study/figures/costs.png)

*Figure 6. Means for the standalone study. Each configuration contained six shams and nine changes at each dose. The conditional policy pays only for pairs it would have requested. The observed experiment always executed both.*

| Users | Seconds | Repeated | Single kJ | Always kJ | Conditional kJ | Conditional time |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 30 | 8/24 | 3.59 | 7.15 | 4.77 | 156 s |
| 1 | 45 | 8/24 | 4.53 | 9.04 | 6.03 | 196 s |
| 3 | 30 | 13/24 | 4.92 | 9.82 | 7.58 | 181 s |
| 3 | 45 | 15/24 | 6.22 | 12.42 | 10.11 | 240 s |

**Selective repetition.** Conditional and mandatory repetition agreed on all 96 classifications here. Replaying the conditional rule skipped 52 second pairs and reduced estimated package energy by 18.6–33.3% depending on the configuration. These savings were never realized on the host. A real early exit changes the timing and thermal history of later jobs. A prior 45 s case illustrates the risk of assuming identical decisions. Its first pair gave +3.98%, while full repetition gave +6.33%. The second candidate overlapped a maintenance episode.

Single and conditional disagreed in 11/96 cases. At three shoppers and 45 s both flagged five larger changes, with only two in common. Repetition can create and remove alerts. Agreement of total counts gives little evidence of agreement on individual changes.

**Cost boundary.** The direct counter covers activation, readiness, driver startup, warm-up, measurement, guard and collector checks within each pair. The sums exclude small between-pair gaps, real revision builds and rollout, queueing, human triage and offline analysis. Gross package joules include activity that could have occurred anyway. Net incremental cost requires a measured no-check counterfactual on the same infrastructure.

## 11. When could testing recover its energy?

Following cost-benefit reasoning for continuous software engineering [15], let C be expected test energy per change, including repeats. Let A be calibration cost shared by H checks, p the prevalence of regressions like the one modeled, q their alert probability, f the fraction of detected cases fixed before exposure, E baseline production J/order and r the fractional increase avoided. Equating cost per change to expected energy avoided gives the required lifetime volume per affected regression

**N = (C + A/H) / (p × q × f × E × r).**

Zero expected benefit gives no finite payback. This simplified scenario assumes comparable test and production changes, a common exposure and full removal of the excess on a fix. In a heterogeneous population, detection, effect size and exposure may covary. Their joint expectation is needed. The model omits false-alert investigation, additional tests and the energy cost of fixes.

### Sensitivity to recalibration

We revisit the previous three-shopper illustration. It assumes 1% prevalence, half fixed, other changes like shams, local E = 0.703 J/order and the earlier K = 176 point estimate r = 5.146%. The observed alert fractions of 3/9 and 5/9 stand in for q. That control’s uncertainty crossed 5%. **These calculations depend on unverified production assumptions.** We leave the one-shopper comparison unidentified and never assign the new control effect to an old alert count.

| Allocation of calibration cost | 30 s conditional | 45 s conditional |
| --- | ---: | ---: |
| Prior scenario with no calibration charge | 81.8 million orders | 61.9 million orders |
| Three-shopper pairs over 100 checks | 171.4 million | 115.7 million |
| Three-shopper pairs over 1,000 checks | 90.7 million | 67.3 million |
| Three-shopper pairs over 10,000 checks | 82.7 million | 62.5 million |

The overnight three-shopper pairs including diagnostics consumed 540.5 kJ. They serve as a workload-specific cost illustration. Charging the full 942.3 kJ session over 1,000 checks raises the figures to 97.4 and 71.3 million. Validation and development costs would add more.

Without a charge, 45 s costs 6.22 kJ versus 4.93 kJ at 30 s in this case mix. It needs a relative alert advantage above 26.2% to recover its energy sooner, holding other inputs fixed. Varying q alone over its exact limits gives 38.9–364.2 million orders for 30 s and 39.9–162.2 million for 45 s. The observed gain is uncertain. At 0.1% and 5% prevalence, the original 45 s scenario ranges from 613.5 million to 12.9 million. Doubling the fix fraction halves each volume. At equal q the shorter check wins on energy.

Daytime calibration cost 537.7 kJ for 72 pairs. A failed calibration still consumes energy. With no new short decisions, q is unobserved and we make no new break-even estimate.

## 12. Integrity and threats to validity

**Execution.** In the standalone study, an initial journal error stopped setup before any experimental arm. We verified restoration and restarted with the corrected timestamp, identical plans and original deadline. All 32 characterization arms and 384 validation arms passed. Validation comprised 3,183,977 requests and 636,797 checkouts with zero failures. Using the direct counter changed one conditional classification near +5.001%.

In the subsequent holdout all 12 blocks, 288 arms and two separate parity checks passed without retries or exclusions. The measured holdout comprised 3,791,082 requests and 758,235 successful checkouts with zero failures. In each study a journey tally exceeded the timed checkout count by one on a single arm. We retained the timestamped completions. Three holdout arms exceeded the 75% smoke CPU ceiling, reaching 78.47%. This was an entry screen. Retrospective exclusion would change the design.

The holdout had a maximum native gap of 2 s and direct gap of 1.005 s. Median absolute disagreement on measured energy was 0.011% and the maximum was 0.145%. Four direct counter wraps were corrected. The maximum sampled temperature was 80 °C with no new package throttling. Holdout collection took 7.10 hours and 932.5 kJ. The full trace including setup and recovery covered 7.20 hours and 942.3 kJ, or 0.262 package kWh.

**Daytime replication.** All 144 calibration and 24 probe runs succeeded with 605,415 checkouts and zero failures. We retained four runs above the smoke ceiling and one tally discrepancy of one checkout. Maximum disagreement was 0.136%. Including waits, setup and recovery, the trace covered 7.06 hours and 702.1 kJ. Upper-control lag-one correlation was 0.57 in twelve blocks. The two calibration sessions shared a calendar date. They supply no independent estimate of day-to-day variation.

**Order and dependence.** Overnight reference CV at 60 s was 0.720% at one shopper and 0.339% at three. The common-dose one-shopper effect averaged 3.60% with reference first and 5.01% with candidate first. The first four groups at that dose and load began with reference, despite overall balance. Its correlation with block number was 0.72. Order, time and prior load can therefore confound an apparent load effect. Reversing pairs reduces linear drift, while a warm service preserves state across groups. The schedule provides one environmental realization per session. A single unusually large block also makes a normal approximation questionable.

**Unchanged controls.** Shams gave −0.09% (95% interval −0.61 to 0.43%) at one shopper and +0.09% (−0.20 to 0.38%) at three. No single sham pair exceeded 5% in either set of twelve. Unchanged code is an easier negative than a near-threshold regression.

**Scope.** The 5% rule concerns an end-to-end closed-loop checkout workload on one host. The instrument simulates extra handler CPU work. It cannot represent I/O waits, data-volume changes, a different request mix, uninstrumented commits or a distributed installation. Neither application power attribution nor a low reference CV resolves these limits. The reference distribution excludes variation across seeds, hosts and builds. Selection and verification on the same host can make a procedure look more transferable than it is.

## 13. Implications and next experiment

**RQ1.** There is insufficient evidence to call 30 or 45 s a reliable minimum. At three shoppers the extra 15 s increased mean conditional cost by 2.52 kJ in the experimental mixture. The observed alert advantage rested on a net difference of two cases. At one shopper the direction reversed. A low-cost advisory signal is possible, with missing measurements and unsupported profiles reported as inconclusive.

**RQ2.** Both three-shopper sessions placed both control intervals on their intended sides of 5%. Only one met the full calibration rule. The daytime upper control would make the detection challenge easier than intended. Changing the tolerance after observing the result would change the question. The fixed K = 176 effect also moved from 5.11% to 5.91%. A two-point fit can propose a dose. Its credibility depends on fresh qualification in the intended environment.

**RQ3.** A cheaper run can still require more affected orders to pay back if it catches fewer regressions. Conversely, the apparent gain of a longer run disappears if the detection advantage vanishes. The 1% prevalence, fix fraction, cost allocation and production energy proxy are unverified. No measured operating point supports a production savings claim.

### What should be tested next?

1. **Separate day and workload history.** Schedule independent days with randomized, balanced periods of mixed and constant load. Hold the build, controls, 1 Hz sampling and measurement windows fixed. Estimate between-day and within-day variation of reference and candidate separately. Prespecify the number of sessions and report every result to avoid repeating until one passes.
2. **Isolate monitoring experimentally.** On a dedicated test system randomize local versus remote monitoring storage while preserving the measurement contract. Balance preceding load and scheduled windows. Track both hosts for cost. Repeated writes and compactions are needed to distinguish them from other scheduled work.
3. **Reserve independent days for validation.** Require reproducible qualification before testing actual early exit at 30 and 45 s. Audit a random subset with full repeats. With zero alerts it takes 72 independent negatives to bring a two-sided exact 95% upper limit below 5%. Allow for multiple policies and clustering.

The reusable element is the procedure for defining work, calibrating controls and declining unsupported choices. The checkout journey, workload profile, meter boundary, switching mechanism and estimated payback remain tied to this deployment.

## References and research record

[1] Danglot, Falleri and Rouvoy (2021). [Can We Spot Energy Regressions using Developers Tests?](https://arxiv.org/abs/2108.05691) Research proposal.

[2] Ardito et al. (2019). [Methodological Guidelines for Measuring Energy Consumption of Software Applications](https://doi.org/10.1155/2019/5284645). Scientific Programming.

[3] Kalibera and Jones (2013). [Rigorous Benchmarking in Reasonable Time](https://doi.org/10.1145/2464157.2464160). ISMM.

[4] Laaber et al. (2020). [Dynamically Reconfiguring Software Microbenchmarks](https://doi.org/10.1145/3368089.3409683). ESEC/FSE.

[5] Zhao, De Matteis and Bogner (2025). [How Does Microservice Granularity Impact Energy Consumption and Performance?](https://arxiv.org/abs/2502.00482) ICSA.

[6] Wang, Li and Tan (2026). [Understanding the Energy Impact of Software Refactoring](https://arxiv.org/abs/2608.06620). Preprint.

[7] Bechet et al. (2026). [EnergyTrackr, a modular energy regressions detection tool](https://snail.info.unamur.be/publication/bechet-2026/). ASE.

[8] Schroeder, Wierman and Harchol-Balter (2006). [Open Versus Closed, A Cautionary Tale](https://www.usenix.org/legacy/event/nsdi06/tech/full_papers/schroeder/schroeder_html/). NSDI.

[9] Linux kernel documentation. [Power capping framework](https://www.kernel.org/doc/html/latest/power/powercap/powercap.html).

[10] Khan et al. (2018). [RAPL in Action](https://doi.org/10.1145/3177754). TOMPECS.

[11] NIST. [Exact binomial confidence limits](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbici.htm).

[12] Fagerland, Lydersen and Laake (2013). [The McNemar test for binary matched-pairs data](https://doi.org/10.1186/1471-2288-13-91). BMC Medical Research Methodology.

[13] NIST/SEMATECH. [Bonferroni’s method](https://www.itl.nist.gov/div898/handbook/prc/section4/prc473.htm).

[14] Prometheus documentation. [Local storage and compaction](https://prometheus.io/docs/prometheus/latest/storage/).

[15] Klotins et al. (2022). [Towards cost-benefit evaluation for continuous software engineering activities](https://link.springer.com/article/10.1007/s10664-022-10191-w). Empirical Software Engineering.

### Artifacts

[Daytime protocol](research/replication/PROTOCOL.md) · [Results and deviations](research/replication/REPORT.md) · [Daytime data](research/replication/study-2026-12-18/) · [Offline replay](research/replication/REPRODUCE.md)

[Holdout protocol](research/validity/PROTOCOL.md) · [Data and checksums](research/validity/study-2026-12-17/) · [Reproduction guide](research/validity/REPRODUCE.md) · [Decision audit](research/validity/AUDIT.md) · [Standalone duration design](research/transfer/PROTOCOL.md) · [Earlier 1 Hz study](research/duration/study-2026-12-15/REPORT.md) · [Poster](docs/POSTER.md)

Session dates use UTC at setup. The overnight holdout used `87c85c6`. The daytime design, assignments and runner were published at [3505c22](https://github.com/marten-ti/sustainable_computing/commit/3505c2212e0cfd0fae33860429b1097bf9e229ad) before collection. We verified checkout and 5 s scrape restoration after both sessions on 18 December, at 06:13 and 15:06 UTC. Offline replay needs no cluster access.
