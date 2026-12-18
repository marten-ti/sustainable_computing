# Decision audit and scientific limits

This supplement separates the [prospective design](PROTOCOL.md) from checks added after collection. The [manuscript](../../PAPER.md) gives the main results. All times below are UTC. The study label uses the date on which the job started.

## What changed in our interpretation?

1. A fixed amount of extra work is a defensible intervention for a transfer study. It cannot serve as a known percentage label across profiles. At K = 176 the new one-shopper interval lies below 5% and the three-shopper interval includes 5%. Counting every unchanged alert as a false positive, every smaller-dose alert as equivalent to a sham, or every missed larger dose as a false negative would obscure different failure modes.
2. The earlier conditional 45 s result of 28/30 was a feasibility finding. Its lower 95% limit was 77.9% and the 0/39 smaller-dose upper limit was 9.0%. Both missed the reliability requirements. In a separate session the apparent advantage over 30 s depended on four discordant decisions. The two session means were less than 0.1 percentage points apart. No reliable minimum follows.
3. The previously reported positive interaction between duration and load is sensitive to weighting and analysis. K = 176 gave 0.47 log points [0.13, 1.17] with the original six-block percentile bootstrap. Averaging matched differences inside each time block and using an unweighted t interval over six means gives 0.65 [−0.25, 1.55]. The second analysis estimates a time-block average, whereas the first estimates a matched-set average. We cannot ascribe the difference to one methodological choice.
4. An early exit and a mandatory repeat happened to agree in 96/96 transfer cases. In the previous study, case f07-d07 showed how this can fail. The first pair was +3.977%, the second +8.733% and the combined estimate +6.329%. Its second candidate overlapped maintenance. A skipped result cannot be assumed correct on a new run.
5. The previous payback calculation omitted workload calibration. The revised scenarios charge an explicit share and vary the number of checks per calibration. They do not measure production savings. The new controls have no independently measured 30 or 45 s detection probability.

## Design choices under scrutiny

| Decision | Why keep it for this test? | Residual risk or alternative test |
| --- | --- | --- |
| Package J/successful order | Keeps completed work in the denominator when slower checkouts lower offered load. | Favors a specific service objective. Track absolute power, throughput, latency, failures and work mix. Equal-work or open-loop exposure could give different results. |
| Fixed seed and closed loop | Preserve journey semantics and the development environment. | One input stream and concurrency setting do not approximate a traffic distribution. A slower arm consumes a shorter prefix. |
| Package energy includes host work | Hardware boundary with two timing paths, including the cost of running the test. | A co-located driver and background tasks can move the ratio. Both readers share hardware. Independent wall metering or a separate driver would change the estimand. |
| Fixed 1 Hz rate, interpolation, 15 s warm-up, 11 s guard | Preserve prior measurement definition, bracket cutoffs under load. | No inference on an ideal interval, sample independence, steady state or instrumentation overhead. A fixed guard can dominate short tests. |
| +5% cutoff, +4% recheck and +4/+6% controls | Operationally explicit margin around a practical threshold. | These are policy choices. A larger control is easier to distinguish. Test performance at a specified effect, and never describe it as universal coverage above 5%. |
| K from a zero-intercept log slope | K = 0 provides a physical origin, with no free intercept to fit from two values. Use historical 60 s data only. | Nonlinearity and session changes can invalidate extrapolation. Extra hashes may alter power and throughput differently. A one-shopper mean of 5.376% missed the 5.5% minimum. |
| Use 60 s to characterize controls | Directly comparable with the previous development estimates. | This is a measurement definition, without proof of duration invariance. Freeze a reference duration and verify the dose on each validation day. |
| Twelve time blocks, two reversed pairs per target | Twelve groups of 12 pairs fit the nine-hour window with setup and recovery time. Opposite orders cancel an additive linear log trend for equally spaced arms. | This provides 12 means per target on one night. The number of orders is irrelevant to degrees of freedom. Abrupt interference survives order reversal. |
| 98.75% marginal t intervals | Covers four planned means with family error at most 5% if the marginal assumptions hold. No independence across means is required for the inequality. | Only 11 degrees of freedom, block dependence and skew threaten coverage. The +8.59% block is influential. A larger number of nights matters more than resampling one night again. |
| Intervals within 3–5% and 5–7%, mean within 0.5 points | Separate the intended side, approximate size and precision. | The mean check cannot demonstrate equivalence within half a point. The distance limits and minimum of ten complete groups are design choices. We report all limits even where a single endpoint changes the verdict. |
| Current CI stance | Advisory only. Expose both measured change and evidence quality. | A successful calibration does not bound alert rates. An invalid measurement or unvalidated profile requires abstention. Restrict conclusions to conditions that were tested. |

## Registered holdout analysis

The public record at [87c85c6](https://github.com/marten-ti/sustainable_computing/commit/87c85c62a3a749fe7aa66cefcc3ca223735713a7) precedes installation of the variant. A dry run processed the entire schedule. The runtime journal records the plan, protocol and development-input hashes. The UTC budget was 17 December 22:59:30 to 18 December 07:59:30. Saved time was not used for a favorable re-test.

| Profile and K | Primary interval | Direct-reader interval | Adjacent-block interval | Range of means omitting one block |
| --- | ---: | ---: | ---: | ---: |
| 1, 148 | 3.691–4.131% | 3.666–4.109% | 3.724–4.097% | 3.873–3.947% |
| 1, 219 | 5.038–5.715% | 5.062–5.718% | 5.051–5.702% | 5.329–5.425% |
| 3, 136 | 3.871–4.232% | 3.880–4.243% | 3.832–4.271% | 4.018–4.085% |
| 3, 203 | 5.414–6.818% | 5.426–6.813% | 5.186–7.049% | 5.891–6.192% |

For the third column of interval estimates we averaged consecutive blocks in fixed pairs (1,2) through (11,12) and used five degrees of freedom. The upper endpoint for K = 203 exceeds 7% by 0.049 points. This changes target qualification while leaving the threshold side unchanged. Pairing adjacent blocks is a sensitivity analysis, with no guarantee of stronger or weaker coverage. All omitted-block analyses are diagnostics only.

The four target groups had lag-one correlations between −0.37 and −0.12. Time rank correlations ranged from 0.00 to 0.43. These small samples cannot establish independence. At K = 203, the six reference-first block estimates averaged +6.46% and the six candidate-first estimates +5.77%. The corresponding one-shopper K = 219 values were +5.18% and +5.58%. These are geometric changes. They describe realized order groups, without controlling for clock time, previous load or maintenance. The one-shopper reference J/order correlated with end temperature (Spearman 0.57). This does not isolate a thermal mechanism.

The intervention has a reproducible power/throughput asymmetry. At K = 176, one shopper had −1.01% package power and −5.10% throughput, giving +4.31% J/order. At three shoppers the figures were +2.58%, −2.41% and +5.11%. Reference J/order averaged 1.107 and 0.705 respectively. All estimates are conditional on this system and workload.

## Execution and departures

- Stock smoke passed at one and three shoppers with 35.1% and 69.6% peak CPU and 9.36 and 12.84 ms p95. Five shoppers reached 79.7%. Two instrumented zero-dose parity checks passed. All 288 holdout arms were attempted once, in frozen order. No quality failures, retries, replacement runs, new deployment changes or outcome-based stopping occurred.
- Arm v03-u3-upper-p2-cand reported 3,539 journeys and 3,538 timed completions. Its timer ended 0.466 ms after cutoff. The request-callback gate uses absolute timestamps and the journey counter uses a flag. The timed row count was retained as planned. Within any valid arm the maximum difference between counts for the five operations was three.
- The 75% peak limit selects a load at smoke. Three later arms passed the registered within-run checks while exceeding 75% momentarily. They remain in the data. Direct sampling recorded four wraps, with maximum gap 1.005 s and no additional thermal throttle.
- The 288-arm period consumed 932.48 kJ over 25,551 seconds. Setup and smoke used 6.24 kJ, parity and its gap 3.45 kJ, and recovery after the final arm 0.17 kJ. The combined trace covers 25,904 seconds. Small offsets between individual pair sums and trace sections reflect gaps and different timestamp boundaries.
- The last arm finished at 06:13:40 UTC. The original checkout specification, original service images, 11 ready deployments, healthy synthetic purchase, inactive instrumentation and original 5 s Kepler scrape were verified. The runner exited successfully. No benchmark process, sampling job or pending change remained. No historical observations were modified.

## Exploratory additions after collection

**Historical reanalysis.** The matched discordance table, equal-block t intervals for the previous comparison and counts within 0.25 points of 5% are post hoc. The exact conditional test is conservative and assumes independent directions under its null. A p-value of 1 in an all-concordant row is a convention for zero information about the direction. See [Fagerland et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC3716987/). The 100, 1,000 and 10,000 check allocation scenarios illustrate the registered amortization question. These counts were not fixed before collection.

**Trigger for the monitoring audit.** Block 10's K = 203 estimate was 8.59%. The first pair measured +5.96% and the second +11.29%. The second candidate coincided with unusually high CPU usage. Comparing the raw time series with the local Prometheus log revealed overlapping maintenance. This motivated a complete review across the five 1 Hz sessions. The event definition, one-hour shift, rankings, choice of comparison group and figures were chosen after this discovery.

**Scope and method.** From the monitoring pod log we retained timestamps and five event names for 33 consecutive block writes from 15 December 13:00 to 18 December 05:00 UTC. We grouped events by write start through the final retained message within one minute and marked an episode containing any “compact blocks” message. These intervals approximate activity. They do not measure CPU time directly. We excluded smoke, the six invalid functional arms and all nested prefixes. We retained valid parity, tuning, characterization and validation arms even when their paired counterpart failed. Counts were 88, 214, 319, 418 and 290 across A, B, C, transfer and holdout. The complete comparison includes all 1,329 valid arms, with one measured window per arm. Group by session, stage, users, full duration and actual K. K = 0 combines true references and sham candidates. Rank 1 means the highest J/order. The mean Prometheus power is a sample mean of the pod attribution series inside the same timed interval.

| Observed overlap | Session and arm | K | Comparable runs | Excess above group median | Rank on both readers |
| --- | --- | ---: | ---: | ---: | ---: |
| Compaction | B · b03-p06-cand | 176 | 34 | 1.62% | 1 |
| Compaction | B · b10-p06-cand | 139 | 54 | 3.11% | 1 |
| Compaction | C · f07-d07-p2-cand | 139 | 78 | 3.86% | 1 |
| Compaction | Transfer · t05-m18-u3-s45-p2-ref | 0 | 60 | 3.84% | 1 |
| Compaction | Holdout · v10-u3-upper-p2-cand | 203 | 24 | 4.90% | 1 |

All five also ranked first under the direct timing path. The historical cases preceded discovery, but were still searched retrospectively. Seven of the eight overlaps without compaction ranked in the top three. Across the 13 actual overlaps the median excess was 1.62%. With all timestamps shifted forward an hour the 14 matches had median −0.10% and none ranked in the top three. The shifted comparison changes the workloads exposed and is only a temporal diagnostic. The five compaction overlaps include a reference as well as candidates. In principle either role can inflate or attenuate an estimated regression.

This is strong descriptive evidence of a candidate interference mechanism on this host. It cannot distinguish compaction from concurrent scheduled activity, and the pod attribution uses the same energy source as the outcome. It also cannot explain the larger-dose 45 s comparison in the transfer study, where none of those cases overlapped the logged events. The analysis changes no registered label or estimate. A prospective test must fix event windows, assignment, exclusions and the cost of deferrals before observing energy.

## Decision for the next study

**First priority is independent-day replication under monitored conditions.** Avoid a new dose search, a third duration, additional applications or CI product work until the three-shopper controls reproduce. Use the same frozen controls and order-reversed groups with time-of-day balance. Keep the primary analysis inclusive. Record preceding workload, maintenance and sham comparisons. Estimate uncertainty across days instead of counting additional requests as evidence. Do not select only quiet windows after inspection.

For the mechanism test, define eligible slots from the known maintenance cadence before observing outcomes. Randomly assign the exposed position to reference or candidate and schedule a comparable quiet pair with randomized role order. Include shams to estimate the signed timing effect without a code change. Audit actual exposure from timestamps. Compare by original assignment first, with realized overlap as a secondary diagnostic. Keep the 1 Hz setting unchanged. A scheduling policy that defers a job must account for its waiting cost. An off-host monitoring intervention would require a separately controlled setup.

If controls remain well separated across independent days, use fresh standalone 30 and 45 s jobs. Include calibration checks excluded from decision counts. Compare actual conditional exit with a randomized subset of full repeats. Predefine sample size using between-day variation, simultaneous bounds, a policy for invalids, expected prevalence and an absolute energy or time budget. A single rule with 0/72 independent negative alerts just reaches the two-sided 5% limit, but has only about a 48.5% chance of zero alerts if the true rate is 1%. A powered design must account for the chance of observing one or more errors.
