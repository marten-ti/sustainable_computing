# Could we reproduce the controls for a 5% energy check?

18 December 2026 · Online Boutique · Three shoppers · 60 s per run · Fixed 1 Hz

**The upper control missed the calibration criterion. We ran no short-duration tests.** The two controls again fell on opposite sides of 5%, but the estimated increase for the upper control was 6.645%. The maximum permitted estimate was 6.500%. A larger change is an easier detection problem. Counting it as a valid +6% challenge would change the experiment.

[Paper](../../PAPER.md) · [Frozen protocol](PROTOCOL.md) · [Recorded decision](study-2026-12-18/study/gate.json) · [Measurements](study-2026-12-18/) · [Offline reproduction](REPRODUCE.md)

## 1. Decision record

The [earlier holdout](../validity/AUDIT.md) had qualified both controls at three shoppers under the primary analysis. Its upper interval crossed the limit when adjacent time blocks were combined. At one shopper the upper control failed even the primary screen. We selected the three-shopper workload for a fresh test on the same host. This selection favors a previously successful configuration. It provides limited evidence about other loads.

The [protocol and assignments](https://github.com/marten-ti/sustainable_computing/commit/3505c2212e0cfd0fae33860429b1097bf9e229ad) were committed and pushed before collection. The branch started from `88df80d`. The time budget ran from 07:58:35 to 16:58:35 UTC. This was the same calendar day on which the earlier overnight session ended.

| UTC | Evidence and action |
| --- | --- |
| 08:01–08:05 | Stock smoke at one, three and five users. Three users passed with 0 failures, 67.52% peak CPU and 12.82 ms p95. Five reached 79.89% CPU. We retained the fixed three-user workload. |
| 08:05–08:07 | Verified schedule, protocol and inference hashes. Installed the same instrumented build and ran a separate 20 s zero-work check at three users. It passed with 72.17% peak CPU and 13.19 ms p95. |
| 08:07–12:07 | Completed all 12 randomized blocks, with two independently scheduled sets of unchanged-software probes between whole groups. |
| 12:07:03 | Computed the gate once. Recorded its input hash, result and a validation_withheld event. No retry, new dose, extra block or threshold change. |
| 13:00 and 15:00 | Completed the two remaining monitoring comparisons. The protocol required these regardless of calibration. |
| 15:04–15:06 | Finished the final neighboring pair. Restored checkout and the original healthy 5 s scrape, compared specifications and images, and verified a synthetic purchase. |

The full [journal](study-2026-12-18/study/journal.jsonl) is chronological. All 240 possible validation arm positions in the [contingent schedule](validation-plan.csv) remain `not_run`. That schedule allowed up to 30 matched sets, each with a 30 s and a 45 s decision and optional repeats. There were **zero attempted validation decisions**. There is no denominator for a new alert probability, invalid rate or comparison of durations. The smoke and parity checks are setup only. No prefix was scored as a short job.

## 2. Replication method

We held the host, checkout binary, product stream seed 20261119, 15 s loaded warm-up, 11 s guard and sampling cadence fixed. Each closed-loop shopper browsed, added a product, viewed the cart and checked out. The driver and monitoring shared the CPU package with the system under test. K specifies extra SHA-256 operations on 4 KiB per checkout. A reference and each unchanged candidate used K = 0. We checked activation identities, leases, invocations, operation counts and digest changes.

For each run we interpolated the summed Kepler active and idle package counters at the start and end of the timed interval. The denominator counts successful checkout callbacks in that half-open interval. A second Linux powercap reader recorded the same physical package through setup and recovery. This checks extraction and timing. Common hardware bias remains possible.

Each block contained two reversed pairs per target (K = 136 and 203), one K = 176 comparison and one unchanged pair. Group order was randomized with seed 2026121802. Each condition began with the reference in six blocks and the candidate in six. Reversed pairs stayed together. This gives 144 runs, 72 pairs, 48 groups and **12 observations per target**. The design replicates the three-shopper subset of the earlier study, with a different order, no interleaved one-shopper work and scheduled breaks. We made no pooled estimate.

For each pair we took the natural log of candidate J/order divided by reference J/order. Averaging the two log ratios in a target group gives one block observation. For n complete blocks we used mean ± t(0.99375, n−1) × SD / √n on that scale. We transformed estimates and endpoints with 100 × (exp(x) − 1). The 98.75% level preserves the previous four-target Bonferroni convention despite only two targets here. Nominal coverage depends on the block assumptions. It provides no guarantee across future sessions.

## 3. Calibration result

| Control | Complete blocks | Estimate | 98.75% interval | Permitted mean | Required interval | Decision |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| K = 136 | 12 | +4.472% | 4.098–4.847% | 3.5–4.5% | strictly inside (3%, 5%) | Pass |
| K = 203 | 12 | +6.645% | 6.353–6.938% | 5.5–6.5% | strictly inside (5%, 7%) | Fail |

Both sample counts exceeded the minimum of ten. Both intervals met the strict containment requirement. The upper estimate exceeded its inclusive ceiling by 0.145 percentage points. Its pointwise 95% interval was 6.429–6.861%, which includes 6.50%. The operational decision is unambiguous. The population mean remains uncertain. Requiring an interval to lie entirely within the narrower point tolerance would be a different rule.

![Overnight and daytime calibration results](study-2026-12-18/study/figures/replication.png)

Small points represent blocks, jittered vertically for legibility. The shaded band marks the acceptable point estimate. The dashed line marks 5%. The horizontal intervals retain the same 98.75% level across sessions. The panels use different horizontal scales.

### Prespecified sensitivity analyses

- **Second reader.** Lower +4.470% (4.103–4.838%) and upper +6.643% (6.356–6.932%) gave the same decisions.
- **Fixed adjacent blocks.** Six averages of consecutive blocks gave intervals of 3.958–4.989% and 6.177–7.115%. The upper control also missed the interval criterion here. Fewer degrees of freedom can widen the interval even without dependence.
- **Influence.** Deleting one block at a time gave 6.594–6.681% for the upper estimate. Every omission still missed the point limit. Lower estimates ranged from 4.399% to 4.551%, crossing the point limit in three omissions. We retained all blocks.
- **Order and time.** With reference first versus candidate first, the lower means were 4.376% and 4.568%. The upper means were 6.723% and 6.567%. Lag-one correlations were −0.027 and +0.572. Rank correlations with block index were +0.420 and −0.448. Twelve blocks give imprecise correlation estimates. The upper series warrants caution about nominal coverage.
- **Mechanism.** Lower package power increased 2.607% and throughput fell 1.785%. Upper power increased 3.941% and throughput fell 2.536%. J/order combines both effects. The 72 calibration references averaged 0.70133 J/order with a sample CV of 0.393%. Overnight the corresponding CV was 0.339%.
- **Other controls.** K = 176 gave +5.907% (pointwise 95% interval 5.476–6.339%). Its earlier three-shopper estimate was +5.112%. This control had no authority to replace K = 203. Unchanged pairs gave +0.028% (−0.168 to +0.224%) with 0/12 above 5%. At the lower and upper doses, 1/12 and 12/12 calibration block estimates respectively exceeded 5%. These describe the 60 s calibration sample. They cannot establish short-job sensitivity or specificity.

[Estimates](study-2026-12-18/study/estimates.csv) · [Diagnostics](study-2026-12-18/study/diagnostics.csv) · [Omissions](study-2026-12-18/study/leave-one-out.csv) · [Reference variability](study-2026-12-18/study/reference.csv)

### Exploratory analysis of the reference

The [session comparison](study-2026-12-18/study/session-comparison.csv) uses the geometric mean of the references paired with each dose and the geometric mean of the corresponding candidates. These are dose-specific summaries. The reference CV above uses all 72 references and an arithmetic mean.

| K | Overnight → daytime reference J/order | Candidate J/order | Effect | Shift in effect |
| ---: | ---: | ---: | ---: | ---: |
| 136 | 0.70478 → 0.70164 | 0.73333 → 0.73302 | 4.051% → 4.472% | +0.421 pp |
| 203 | 0.70506 → 0.70118 | 0.74816 → 0.74777 | 6.114% → 6.645% | +0.531 pp |
| 176 | 0.70552 → 0.70089 | 0.74159 → 0.74229 | 5.112% → 5.907% | +0.794 pp |
| 0 | 0.70527 → 0.70143 | 0.70588 → 0.70163 | 0.087% → 0.028% | −0.058 pp |

At K = 203 the matched reference fell 0.550% and the candidate fell 0.052%. The change in log ratio is exactly the change in log candidate minus the change in log reference. In units of 100 times a natural log, the components were −0.052 and +0.552, summing to +0.500 log points. Percentage-point differences in the table are calculated on the back-transformed scale before rounding. At K = 136 the reference also moved more than the candidate. At K = 0 both moved together.

This accounting identity suggested a specific next experiment. A stable CV within a session can coexist with a shift in the reference across sessions. Time, load history, host state and breaks all changed together. Neither session is an independent sample of days, and the denominator comparison was developed after seeing the results. It cannot identify a causal mechanism or justify a corrected calibration.

## 4. Prospective monitoring comparisons

The prior [retrospective audit](../validity/AUDIT.md) found five windows overlapping compaction that ranked highest in their comparison groups. Before this session we chose four expected database writes, one with expected compaction. We ran an unchanged pair at each event and four minutes before and after it. Position and role of the target were randomized across events and held fixed within each triplet. All arms used K = 0.

For a pair let L be log(target J/order / partner J/order). Each event contributed L(center) − [L(before) + L(after)] / 2. We analyzed assigned timing and then checked recorded overlap. Each central target began 15.18–15.54 s before its assigned minute. All four contained the corresponding logged episode. No partner, flank or calibration run overlapped any of these episodes. A log interval from write start through the final retained checkpoint or compaction message within a minute approximates activity. It cannot time every background operation.

| UTC | Target and position | Episode overlap | Target vs partner | Adjusted J/order | Direct reader | Adjusted throughput |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 09:00 | Candidate first | 5.126 s | +1.066% | +0.616% | +0.610% | −0.817% |
| 11:00 | Reference second | 12.869 s | +3.229% | +3.159% | +3.208% | −2.136% |
| 13:00 | Reference first | 5.906 s | +0.288% | +0.673% | +0.649% | −0.504% |
| 15:00 | Candidate second | 5.438 s | +2.210% | +1.626% | +1.567% | −0.901% |

![Scheduled pairs and event-level contrasts](study-2026-12-18/study/figures/scheduled.png)

Dotted segments in A show the two flanks’ geometric mean. Panel B applies the within-event adjustment. The experimental unit for this comparison is **one scheduled event**. The mean adjusted effect was +1.513% (descriptive 95% t interval −0.353% to +3.414%, df = 3). The direct estimate was +1.503% (−0.407% to +3.449%). Mean power increased 0.405% (−0.427% to +1.244%) and throughput fell 1.091% (−2.231% to +0.062%). All four energy effects were positive and all four throughput effects negative. The intervals include zero.

Only 11:00 included compaction. Estimated Prometheus power averaged 1.371 W during that target and 0.183 W during its partner. Because the reference was targeted, the ordinary candidate/reference result was −3.128%. This differs from the +3.229% oriented ratio and the +3.159% adjusted contrast. **No assigned candidate/reference comparison exceeded +5% in twelve pairs.** Four clustered triplets cannot estimate the frequency of false alerts. The prior five events remain exploratory and are excluded from this calculation.

Maintenance times were fixed. Other scheduled processes, clock time and carryover can affect the contrasts. The waits before the last two triplets were approximately 48 and 108 minutes because validation was withheld. Only one event included compaction. We cannot assign the pattern to compaction, infer causation or explain the earlier duration result from these data. We did not subtract monitoring power or exclude any run based on energy.

[Logged events](study-2026-12-18/study/prometheus-events.csv) · [Assigned pairs](study-2026-12-18/study/probe-pairs.csv) · [Contrasts](study-2026-12-18/study/probe-contrasts.csv) · [Intervals](study-2026-12-18/study/probe-summary.csv)

## 5. Cost and break-even

| Trace component | Seconds | Gross CPU package kJ |
| --- | ---: | ---: |
| Setup and stock smoke | 255.6 | 6.35 |
| Instrumented parity | 48.8 | 2.00 |
| Calibration, 72 pairs | 12,776.8 | 537.72 |
| Monitoring probes, 12 pairs | 2,130.5 | 89.67 |
| Scheduled waits | 10,158.0 | 65.89 |
| Short-duration validation | 0 | 0 |
| Recovery and remaining gaps | 54.4 | 0.49 |
| **Full sampled trace** | **25,424.0** | **702.12** |

The [trace partition](study-2026-12-18/study/costs.csv) includes about 7.06 hours or 0.195 CPU package kWh. Calibration averaged approximately 177.5 s and 7.47 kJ per pair including switching, warm-up, guard and checks. Scheduled waits include unrelated host activity and some offline checking. Small residual gaps include boundary and clock differences. These totals exclude work before and after the trace. There was no matched no-study energy baseline. Gross package energy cannot establish incremental wall electricity.

A failed qualification already cost 537.72 kJ in calibration pairs. Under a hypothetical allocation across 1,000 later checks that alone adds 0.538 kJ per check. How often a deployment needs recalibration, including unsuccessful attempts, determines the actual allocation. The monitoring triplets and scheduled waits were research costs.

The paper’s historical scenario uses expected check cost plus calibration allocation, divided by regression prevalence, alert probability, fix fraction and energy avoided per exposed order. This session provides no new short-job alert probability. We did not substitute 60 s results or apply today’s effect to earlier alert counts. The planned scenario grid was contingent on qualification. **There is no new payback estimate or optimal duration.**

## 6. Integrity and departures

- All 144 calibration arms (2,587,667 requests and 517,552 successful checkouts) and 24 probe arms (439,313 and 87,863) completed once. Their 3,026,980 requests and 605,415 checkouts exclude setup. One instrumented parity arm contributed another 6,075 requests and 1,215 checkouts. All 169 instrumented arms had zero failures. No exclusions, retries, replacement events or modifications to the frozen schedule were made.
- On `c02-sham-p1-cand`, the journey tally was 3,646 and the timed checkout count 3,645. The end timer fired about 0.77 ms after the requested cutoff. We used the prespecified 3,645 successful callbacks inside the timed interval. The mismatch is consistent with a boundary race. This arm was outside the two primary target groups.
- Three calibration arms and the 11:00 targeted reference exceeded the 75% entry threshold during collection. Maximum peak CPU was 78.80%. Applying the smoke threshold retrospectively would introduce a new exclusion rule. All four were retained. No new package throttling was recorded. Maximum sampled temperature was 81 °C.
- One 60 s probe arm contained 59 native samples. All met the coverage and bracketing requirements. Maximum native gap was 2 s and maximum powercap gap 1.00314 s. We corrected two wraps. Median absolute reader disagreement was 0.0135% and maximum 0.1364%. Both readers use the same physical package.
- Before collection a synthetic boundary case exposed floating-point ambiguity at the 4% repeat threshold. The frozen runner compares decimal energies as exact fractions for this decision. That path was never used on measured data. During offline development we normalized integer block keys to JSON strings for a replay assertion and corrected a test import path. Neither affected live data or the gate. The between-session decomposition is exploratory. The other diagnostics follow the protocol.
- The [checkout recovery record](study-2026-12-18/study/restoration.json) confirms specification equality, original images, no injected work and a healthy synthetic purchase. The [scrape recovery record](study-2026-12-18/study/monitor-restored.json) confirms specification equality and a healthy 5 s target. The runner exited successfully. No new work was launched to consume the remaining budget.

## 7. What would strengthen the paper most?

The defensible conclusion concerns **how qualification can fail even with low within-session variation**. The build, seed, workload definition, host, meter boundary and load history matter. No result here supports a universal K, duration or payback. For this system the current signal should remain advisory. In CI, a failed calibration should return an inconclusive outcome and preserve the evidence.

1. Predefine independent days and a balanced crossover of mixed versus constant preceding workloads on each day. Retain the same controls, sham, cadence and thermal diagnostics. Analyze references and candidates separately as well as their ratio. Estimate day-level variation before choosing a validation sample. Report every session. Repeating until a passing session appears would bias selection.
2. If monitoring is a target of inference, randomize local versus isolated storage on a dedicated testbed while preserving 1 Hz observation. Balance recent workload and collect many scheduled writes and compactions. Meter both hosts for total-cost claims.
3. Separate dose development from qualification and short-job validation. Freeze any new mapping on development data and evaluate it on independent days under the existing tolerances. Require a prespecified replication criterion. Only then validate actual conditional stopping, with randomized mandatory repeats and adequate independent negative and positive controls. Establish that the effective change at short durations still represents the intended challenge.

The reusable pipeline components are randomized scheduling, explicit gates, matched estimation, accounting for abstentions and energy, and evidence retention. The checkout callback, workload stream, dose switch, traffic model and production exposure remain specific to the system. The [paper](../../PAPER.md) gives the academic context, standalone duration comparison, economic assumptions and references.
