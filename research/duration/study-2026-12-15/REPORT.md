# How long should an energy regression check run?

**Online Boutique · 15–16 December 2026 · Fixed 1 Hz sampling · CPU package joules per successful checkout**

## Decision

**Pilot a 45-second measurement per arm with one conditional repeat. Keep the result advisory.** Run the reference and candidate in randomized order. If the measured increase is at most 4%, stop with no alert. Otherwise run a fresh pair in reverse order. Alert only if the geometric mean of both candidate-to-reference ratios exceeds 1.05. If a required measurement fails, return no decision.

| Research question | Finding |
| --- | --- |
| Is there a reliable single-run duration? | No tested single-pair duration from 10 to 100 s satisfied both point targets through every longer window. The planned 80 s test flagged 4/53 low controls and detected 30/34 high controls in the larger session. |
| What worked on fresh runs? | At 45 s, conditional repetition detected **28/30 high controls**, flagged **0/39 valid low controls** and **0/10 shams**. One required pair failed. The achieved control changes were about +4.19% and +5.24%. |
| Can it block merges? | Evidence is insufficient. The exact 95% upper limit on low alerts is **9.0%**, above the 5% goal. The detection lower limit is **77.9%**, below 80%. Two decisions changed under a timing cross-check. |
| What does it cost? | About **147 s and 6.15 kJ** for a typical sham. Two pairs took about **295 s and 12.45 kJ** on high controls. In the experimental mix, conditional replay saved **14.9%** of package energy versus always repeating. |
| Where should research go next? | Validate a **30 s** challenger on new runs against the frozen 45 s rule. Test actual software revisions and a second workload before investing in a generic CI service. |

Here a **low control** is an intentionally increased workload whose average energy change was below 5%. A **high control** averaged above 5%. A **sham** runs the same reference on both sides. A low-control alert and a sham alert answer different questions. Neither establishes the false-positive rate on ordinary commits.

## 1. The scientific question

The operational target was to flag a measured increase **strictly greater than 5%**. The design sought at most 5% alerts on a control near +4% and at least 80% detection on a control near +6%. This separation makes the problem estimable. For an unbiased continuous estimate with symmetric noise centered exactly on the threshold, about half the observations will exceed it. More seconds alone cannot make that probability 80% at the boundary. A test designed to detect +5% against zero would require a different decision rule.

The earlier 5 s campaign found a 300 s to 120 s reference variability ratio of 0.60, with a 95% block interval of 0.37–0.94. That study used a different alert threshold and a +1.86% intervention. It motivated checking longer durations but supplies no observations to the present estimates. Here the sampling interval remained **one second**. We cannot estimate how changing the sampling frequency affected precision.

We first tested the prior 80 s prediction and explored the full duration curve. When longer windows continued to produce near-boundary errors, we used the extended deadline to evaluate an order-reversed repeat on fresh runs. This also distinguishes the cost of collecting more seconds in one run from restarting the workload.

## 2. Design and measurements

### What was held constant

The dedicated Debian host ran an Intel Core i7-6700, one CPU package, the powersave governor and single-node MicroK8s. Online Boutique had 11 application deployments with one replica each. The co-located Locust driver ran three closed-loop users with seed 20261119, no think time, a 15 s loaded warm-up and an 11 s loaded guard. A journey visited home and product, added to the cart, viewed it and checked out. The driver verified response content. All three sessions passed smoke with zero three-user failures, peak CPU from 67.6% to 71.0% and p95 latency below 13 ms. Five users exceeded the 75% smoke CPU ceiling each time.

The primary measure was the interpolated change in the sum of Kepler active and idle package counters divided by successful checkout completions in the same half-open interval. A lower value is better. The analysis uses the actual work completed, so a change in throughput counts. We pinned the boot, pod identities, images, deployment generations and meter labels within sessions. A benchmark-only ServiceMonitor used a 1 s interval and 900 ms timeout. Native observations had to be fresh, synchronized, monotone and bracket the window, with a median spacing near one second, at least 95% coverage and no gap above 2.1 s. The separate Linux powercap reader sampled every monotonic second and corrected counter wraps.

Both readers observe the **same package**. Their agreement checks the data path and alignment. It cannot establish absolute accuracy. The package includes generator and background activity. It excludes much of the rest of the machine. Application-attributed joules are secondary. See the [Linux powercap interface](https://www.kernel.org/doc/html/latest/power/powercap/powercap.html) and [Kepler configuration](https://raw.githubusercontent.com/sustainable-computing-io/kepler/v0.13.0/docs/user/configuration.md).

### Calibration and control labels

We reused a digest-verified Go build of checkoutservice with a leased setting. K controls the number of extra SHA-256 operations over a fixed 4 KiB buffer per order. The reference uses K=0 in the same build. Each activation required acknowledgement, matching operation counts and an unexpired lease. A synthetic shopping transaction and a K=0 smoke checked basic function. These checks do not prove energy equivalence to the unmodified binary.

Separate balanced 60 s pairs tested three settings per target, two pairs per setting. Four additional pairs per target confirmed the selected values. The 20 calibration pairs were excluded from validation.

| Target | K values tried | Frozen K | Confirmed change | Session B, 80 s | Session C, paired 45 s |
| --- | --- | ---: | ---: | ---: | ---: |
| Low, +4% | 150, 168, 139 | 139 | +4.365% | +4.491% | +4.195% |
| Midpoint | Rounded K midpoint | 158 | — | +4.968% | — |
| High, +6% | 225, 195, 176 | 176 | +5.467% | +5.553% | +5.237% |
| Sham | Same build on both sides | 0 | — | −0.013% | −0.093% |

The controls straddled 5% but missed the exact target changes. The energy effect of a fixed work count depends on operating conditions. In C the high control was only **0.237 percentage points** above the threshold. In particular we did not directly estimate detection at exactly +6%. The same K produced different shifts in different sessions, which argues for recalibration after material workload or environment changes.

### Execution and deviations

| Session | Design and purpose | Attempted validation arms | Valid arms | Valid comparisons |
| --- | --- | ---: | ---: | ---: |
| A | Calibration, then blocks 1–2 of the 100 s design | 48 | 47 | 23/24 pairs |
| B | Reinstalled and repinned, blocks 3–11 | 216 | 213 | 105/108 pairs |
| C | Fresh 45 s runs, 10 blocks of 8 decisions with two pairs each | 320 | 318 | 158/160 pairs, 78/80 complete four-arm decisions |

Across sessions there were **584 validation arms, six functional failures and no infrastructure-invalid arms**. The valid arms completed 2,437,733 checkouts. The campaign also ran 40 calibration arms, three parity runs and separate smoke stages. These are counts of work performed. Effect estimates stay stratified.

- The original 100 s plan used 12 randomized blocks with six low, four high, one sham and one midpoint pair per block. The order was balanced within conditions or across adjacent blocks. Twelve was a time-budgeted design, not a power guarantee. The last arm in A block 2 missed a product marker. The first controller stopped the session and restored the deployment. Its final CSV still called that arm unrun. The journal proves it was attempted and failed. The reconciled table preserves this distinction.
- After diagnosis, we changed the controller to verify deployment state and a fresh shopping transaction after isolated functional failures. We repeated smoke, retained the frozen plan and calibration, and resumed at block 3 without replay. Three more arms in B missed a cart or order marker. No outcomes were replaced. Block 12 did not fit the original deadline and recovery reserve. The extension funded a new question and new schedule.
- C used four low, three high and one sham decision per randomized block. Each decision used four distinct 45 s runs in ABBA or BAAB order. The letter A denotes reference here, independently of session names. Two low candidate arms missed response markers, one in the first pair and one in the second. Both health reviews passed. No failed run was replayed. The second failure occurred after a first result of +3.54%, where the conditional policy would already have stopped.
- All six failed arms had one failed request each. Their original outputs and retrospective counter exports remain available. Eight successful runs had a one-checkout difference between the journey tally and timed request rows, consistent with a callback just after cutoff. We used the timed completions. No external restart, reboot, sustained counter outage or new thermal throttle was observed. Post-run CPU temperature readings ranged from 50 to 78 °C. Some validation peaks exceeded the smoke CPU limit, reaching 79.3%. We retained those runs under the registered rules.
- Execution began at 13:49 CET on 15 December. The final validation arm ended at 08:04:31 CET on 16 December. Restoration was verified at 08:05:23 CET, before the extended 08:30 deadline. Each session restored the original checkout spec and images, verified a shopping transaction, removed injected work and restored the original monitor. The final live check found 11/11 deployments ready, no Kubernetes jobs and the 5 s Kepler target healthy. Existing pilot data were preserved.

### Statistical analysis

For each pair we computed the natural log of candidate J/checkout divided by reference J/checkout, respecting assigned roles in either order. For repeated decisions we averaged the two log ratios before exponentiating. The estimand is the proportion of decisions crossing the threshold for each independently assigned control class. We report valid-only point estimates and two-sided 95% Clopper–Pearson intervals, plus bounds assigning invalid attempts either outcome. Exact intervals assume independent trials. They may be optimistic under serial dependence. We require both relevant confidence limits to clear the targets for strong evidence.

We resampled whole time blocks 20,000 times, preserving shared prefixes and common policy outcomes, using seeds 20261215 and 20261216. Percentile intervals describe sensitivity to the observed blocks. Resampling cannot generate unseen errors. In particular two blocks in A are far too few for stable uncertainty estimates. Multiple windows are exploratory and intervals are pointwise. No HTTP request, one-second sample or prefix was treated as a fresh trial. See [Kalibera and Jones on repetition levels](https://kar.kent.ac.uk/33611/45/p63-kaliber.pdf), [Ardito and colleagues on software energy measurement](https://doi.org/10.1155/2019/5284645) and [NIST on exact binomial limits](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbici.htm).

## 3. What extending a single pair bought

Each arm in A and B ran for 100 measured seconds. We scored the first 10, 15, 20, 30, 45, 60, 70, 80, 90 and 100 seconds using actual request timestamps and native counters. This is a matched duration comparison. It does not reproduce all scheduling effects of separate shorter runs.

![Session B reference variability, low alerts and high detection by duration](figures/duration.png)

*Figure 1. Session B. Shading gives block-bootstrap intervals for reference CV and exact binomial intervals for alert rates. Dashed lines mark reliability targets. The vertical line marks the planned 80 s test.*

| Seconds per arm | Reference CV, A | Reference CV, B | B low alerts | B high detections | B seconds per attempt | B package kJ |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 0.624% | 0.715% | 13/53 | 25/34 | 82.7 | 3.41 |
| 15 | 0.422% | 0.552% | 10/53 | 26/34 | 92.4 | 3.83 |
| 20 | 0.402% | 0.481% | 9/53 | 27/34 | 102.2 | 4.25 |
| 30 | 0.340% | 0.417% | 8/53 | 29/34 | 121.6 | 5.10 |
| 45 | 0.318% | 0.383% | 6/53 | 29/34 | 150.8 | 6.36 |
| 60 | 0.298% | 0.383% | 4/53 | 28/34 | 179.9 | 7.62 |
| 70 | 0.300% | 0.362% | 4/53 | 30/34 | 199.4 | 8.46 |
| **80** | **0.287%** | **0.351%** | **4/53** | **30/34** | **218.8** | **9.30** |
| 90 | 0.285% | 0.343% | 4/53 | 32/34 | 238.3 | 10.15 |
| 100 | 0.306% | 0.327% | 4/53 | 31/34 | 257.7 | 10.99 |

CV is the sample standard deviation divided by the mean of reference J/checkout, expressed as a percentage, across 23 and 105 valid pairs. B’s 80 s estimate was 0.351% (block interval 0.264–0.411%). At 100 s it was 0.327% (0.240–0.382%). The table charges full cost for invalid attempts. For valid prefixes we remove unused measured seconds and their trace energy, retaining observed setup and guard costs. Only 100 s was executed as a full run in this table.

At **80 s in B**, low alerts were 7.5% (95% interval 2.1–18.2%) and high detection was 88.2% (72.5–96.7%). Including invalid attempts gives ranges of 7.4–9.3% and 83.3–88.9%. Shams gave 0/9 alerts and midpoint controls 4/9. In A the corresponding counts were 1/11 low, 8/8 high, 0/2 sham and 1/2 midpoint. At 100 s in B the low count remained four, with three cases shared with 80 s. The extra 39 seconds per attempt yielded one additional net high detection.

**No tested single-pair policy cleared the sustained point criteria in either session.** The shortest-duration search required passing at every longer tested prefix. No duration qualified in 84.9% of B block resamples and 74.9% of A resamples. Those fractions describe how stable the selection was under resampling. The advisor also abstained under its confidence-bound criterion.

Reference variability alone misses a major source of error. In B at 80 s, reference-first low controls averaged +4.32% with 0/27 alerts. Candidate-first controls averaged +4.67% with 4/26 alerts. High controls likewise shifted from +5.39% to +5.73%. Reference energy had little monotonic drift (Spearman ρ ≈ 0.001), yet adjacent reference measurements correlated (ρ ≈ 0.34). One retained low case, b10-p06, reached +16.0% at 30 s. The candidate drew 46.16 W against 42.60 W and achieved 57.03 against 61.07 checkouts/s. At 80 s the difference was still +8.4%. This motivated testing a reversal. The observations cannot distinguish causal order effects from transient environmental variation.

## 4. Fresh 45 s validation

The follow-up protocol was frozen before validation in local commit 2cbb4ad. We chose 45 s because variability had flattened between 45 and 60 s in B and there was time for up to 80 independent four-arm decisions. This is a pragmatic design choice. It does not imply a fitted optimum.

We collected both pairs every time, regardless of the first outcome. We compared three policies on the same decisions. The **single** policy alerts on a first-pair ratio above 1.05. **Repeat all** averages both log ratios. **Conditional** stops at or below 1.04 and otherwise uses that same average. A missing required pair produces no decision. The conditional policy is a prospective replay. A deployed early exit could change the next run's thermal or cache state.

![Confidence intervals for low and high alert rates and the cost per attempted decision](figures/confirmation.png)

*Figure 2. C used 40 low, 30 high and 10 sham decisions. Lines are two-sided exact 95% intervals. Cost bars include invalid attempts. The experimental mix deliberately overrepresents difficult cases.*

| Policy | Low alerts, 95% interval | High detections, 95% interval | Sham alerts | Valid decisions | Repeats |
| --- | --- | --- | ---: | ---: | ---: |
| Single | 2/39 · 0.6–17.3% | 26/30 · 69.3–96.2% | 0/10 | 79/80 | 0 |
| Repeat all | 1/38 · 0.1–13.8% | 28/30 · 77.9–99.2% | 0/10 | 78/80 | 80 |
| Conditional | 0/39 · 0–9.0% | 28/30 · 77.9–99.2% | 0/10 | 79/80 | 56 |

The single-pair low rate was **5.13%**, narrowly above the target. Both repeat policies met the point criteria. Neither met the confidence criteria. Counting all invalid low decisions as alerts gives 7.5% for single, 7.5% for repeat all and 2.5% for conditional. Counting them as non-alerts gives 5.0%, 2.5% and 0%. All high decisions were valid. Ten clean shams still allow a 30.8% upper confidence limit.

**The repeat helped some cases and hurt others.** Of 30 high controls it corrected four initial misses and lost two initial hits. The net gain over single was 6.7 percentage points (paired block interval −6.7 to +20.0). The conditional low rate fell by 5.1 points (−12.5 to 0). All 30 high controls triggered a recheck, so the two repeat rules used identical measurements there. The paired differences leave a detection advantage uncertain. The clearest evidence is for **saving work versus mandatory repeats**, conditional on the observed mix.

The geometric shifts from the complete paired controls were +4.195% (block interval +4.066 to +4.355%) and +5.237% (+5.178 to +5.294%). Conditional scoring reduced the apparent low effect to +4.043% because it retains quieter first observations. Use the complete paired estimates for effect reporting. Reference CV was 0.305% on first pairs, 0.395% on second pairs and 0.355% across 158 valid pairs.

The high control raised package power by **2.74%** and reduced successful throughput by **2.38%**, giving about **5.24% more energy per checkout**. Request p95 rose 14.2% in geometric terms and generator CPU time fell 4.4%. A watts-only threshold would miss the average change. The closed-loop generator partially offsets the added work. A separately hosted generator or fixed arrival rate could produce different estimates.

### Two decisions explain why zero alerts is fragile

The continuously logged direct package counter and the primary Kepler path had median absolute full-window energy differences of 0.0054%, 0.0045% and 0.0156% in A, B and C respectively. C’s maximum difference was 0.0971%. The largest native sample gap was 2 s and the direct logger's maximum gap was under 1.005 s. Native coverage in valid windows reached at least 99/100 or 44/45 samples.

On a full replay with the direct reader deciding **both** whether to repeat and whether to alert, C changed from **0/39 to 1/39 low alerts** and **28/30 to 27/30 high detections**.

- In f07-d07 the first low result was +3.977% on Kepler and +4.030% on the other path. The second pair was about +8.7%. A tiny first-stage difference therefore decided whether the unusually large second result was included.
- In f06-d04 the high-control geometric change was +5.009% on Kepler. Direct timing put the combined estimate below 5%.

We retain the prespecified Kepler result. The cross-check demonstrates sensitivity to measurement alignment, even when individual energy totals agree closely. The protocol should predefine how to report ambiguous measurements and measure the cost and coverage of abstentions. Silently rounding to whole percentages would change the policy.

### Exploratory shortening after validation

After the locked analysis, we reran the conditional rule on shorter prefixes in C. The same full-arm quality decisions were retained. All shorter costs are projected. These rows share the same 80 decisions and cannot independently validate a selected duration.

| Seconds per arm | Low alerts | High detections | Shams | Repeated | Mean seconds | Mean package kJ |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 3/39 | 20/30 | 0/10 | 47 | 123.6 | 5.09 |
| 15 | 0/39 | 19/30 | 0/10 | 53 | 146.0 | 6.05 |
| 20 | 1/39 | 23/30 | 0/10 | 54 | 163.7 | 6.81 |
| **30** | **0/39** | **26/30** | **0/10** | **56** | **199.9** | **8.37** |
| 45 | 0/39 | 28/30 | 0/10 | 56 | 250.5 | 10.56 |

**30 seconds is the shortest tested conditional window that met both point criteria through 45 seconds.** It would reduce package energy by 20.7% relative to conditional 45 s in this sample, at a cost of two additional misses. Its detection interval is 69.3–96.2%. True standalone 30 s jobs, their failure rate and their timing effects remain unobserved. Below 30 s, high detection fell short. These data do not establish an optimum between grid points.

## 5. Energy and time economics

Direct RAPL deltas cover selection, switch, readiness, startup, warm-up, measurement, guard and collector checks within each pair. The two-pair figures sum the two group intervals. They omit small gaps between groups, subsequent offline reporting, queueing, image builds, provisioning and real version deployment. Failed attempts retain their costs. In the experimental mix, the observed or replayed costs per attempt are as follows.

| 45 s policy | Seconds | Package kJ | Runner hours per 100 | Package kWh per 100 |
| --- | ---: | ---: | ---: | ---: |
| Single | 147.3 | 6.21 | 4.09 | 0.172 |
| Repeat all | 294.8 | 12.42 | 8.19 | 0.345 |
| Conditional | 250.5 | 10.56 | 6.96 | 0.293 |

Against mandatory repetition, conditional scoring saves 44.2 seconds (paired block interval 36.8–51.6) and 1.86 kJ (1.54–2.17) per attempt. It costs 103.2 seconds and 4.35 kJ more than a single pair. The 24 avoided repeats include ten shams, 13 valid low early exits and one invalid first pair. Workloads near the threshold cost more to assess.

Across the three continuous traces we measured **2.636 MJ, or 0.732 CPU-package kWh**, covering 18.20 hours. The validation periods consumed 2.443 MJ in 16.00 hours. Calibration consumed 151.0 kJ in 59.2 minutes. The remaining traced time includes parity, smoke, installation, restoration and idle time, including the pause after A. Gaps between traces, early setup and final analysis are outside that total. The full campaign actually paid for every second pair. Replay savings describe a future policy.

### When could a test repay its energy?

Let **C** be expected incremental test joules per change including rechecks, **p** the probability that a change introduces a comparable regression, **q** its detection probability, **f** the fraction of detected regressions fixed before exposure, **E** baseline J/operation and **r** the fractional increase avoided. The break-even number of affected operations per regression over its avoidable lifetime is

**N = C / (p × q × f × E × r).**

This follows by equating testing cost to expected avoided energy per tested change. Zero benefit gives no finite payback. It assumes each fix avoids the full increment for N operations without overlapping savings. If the measured package is already busy, the true incremental cost may be lower. Builds, real deployments, triage and retests may increase it. This framing follows the general concern with costs and benefits in [continuous software engineering](https://link.springer.com/article/10.1007/s10664-022-10191-w).

Use C’s reference mean **0.7022 J/checkout** only as a proxy for production. The high dose averaged **+5.237%** on complete paired measurements. We hold that physical effect fixed across the three policies in C. Detection is hits per attempt, counting missing high decisions as misses. In this example q = 28/30 for conditional. For the other changes we mix measured sham and low-control costs. These are hypothetical case mixes. No production prevalence, lifetime traffic or electricity bill was measured.

| Regression prevalence | Conditional kJ/change if others are shams | Break-even, 50% fixed | Break-even, 100% fixed | Break-even, 50% fixed if others are low controls |
| ---: | ---: | ---: | ---: | ---: |
| 0.1% | 6.15 | 358.5 M | 179.2 M | 597.1 M |
| 1% | 6.21 | 36.2 M | 18.1 M | 59.8 M |
| 5% | 6.46 | 7.53 M | 3.76 M | 12.1 M |

![Modeled affected checkouts to recover testing energy](figures/payback.png)

*Figure 3. Both axes use logarithmic scales. Half of detected regressions are assumed fixed. Lines connect hypothetical scenarios. M denotes millions of affected checkouts.*

At 1% prevalence with otherwise unchanged work and half fixed, the detection interval alone moves the 36.2 M estimate to **34.0–43.3 M**. This range excludes uncertainty in effect size, rechecks, production energy, prevalence and response. With 1,000 future changes, charging the entire observed study energy equally to them adds 2.64 kJ per check and raises the example to 51.5 M. A reusable profile can spread calibration costs across more checks. A different workload may make that profile invalid.

**Which policy pays back first depends on the change mix.** At 1% prevalence and half fixed, single, conditional and mandatory checks require 38.6 M, 36.2 M and 71.7 M checkouts respectively if other changes are shams. If 10% of the non-regressing changes resemble the low control, the first two nearly tie at 38.6 M and 38.5 M. The modeled crossover is around 10.3% near-boundary negatives. This sensitivity calculation rests on ten shams and two net extra detections. When repeat frequency rises, evaluate both recovered energy and the cost of unwanted alerts.

For example, even with 93.3% sensitivity and 1% prevalence, a true negative-class alert rate of 1% implies **48.5% precision**. At a 5% alert rate that falls to **15.9%**. The zero observed conditional alerts in this small sample cannot justify a production precision of 100%. With 1% prevalence, 80% precision would require a negative-class alert rate around 0.24% or less. This is a reason to run in shadow mode and measure the actual change distribution before gating.

## 6. Turning the study into a CI check

**The live experiment is tightly coupled to Online Boutique. The decision mathematics is portable.** The current driver knows five HTTP operations, response markers and checkout success. The deployment controller assumes one specific Go service, one replica, host-mounted configuration, a fixed namespace and 11 pods. The collector assumes one package, Kepler series and local powercap. The original CLI supports the baseline only. A change to K in the same running process is much cheaper than a real revision rollout.

The prototype separates two small operations in `advisor.py`. The offline `advise` command accepts a duration grid of matched, labelled comparisons, an alert threshold, maximum low rate, minimum detection, sample minimum and time or energy caps. It minimizes the specified cost among sustained candidates or abstains. The stricter bounds option checks interval endpoints. The `score` command consumes one or two verified pairs with energy, successful units, order and context. It can return no alert, repeat, alert or abstain. These commands do not autonomously deploy arbitrary systems or guarantee trustworthy inputs.

A practical integration would use a trusted, isolated measurement runner and an ordinary scoring job. A team supplies a workload, correctness oracle, successful unit, revision switch, readiness and rollback adapter, meter and environmental fingerprint. The runner must verify these and enforce exclusive access. Bind calibration to the profile, keep the same measurement boundary and fixed 1 Hz rate, and invalidate on drift. Avoid running untrusted PR code with benchmark-host privileges. The included [CI guide](../CI.md) and example reusable workflow cover scoring. The workflow step was exercised locally with synthetic valid and invalid inputs. There was no hosted CI deployment. See [GitHub’s reusable workflow guidance](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows) and [runner security guidance](https://docs.github.com/en/actions/reference/security/secure-use).

The academic contribution worth testing is **how cheaply a calibrated decision transfers to an unseen system under explicit error limits**. [Laaber et al.](https://www.ifi.uzh.ch/dam/jcr%3A2e51ad81-856f-4629-a6e2-67d382d337c2/fse20_author-version.pdf) studied dynamic stopping in performance microbenchmarks. [Danglot et al.](https://arxiv.org/abs/2108.05691) proposed developer tests for energy regression research. [EnergyTrackr](https://snail.info.unamur.be/publication/bechet-2026/) already provides modular commit-history energy analysis. A further generic dashboard alone would contribute little. The open question here is whether control-based calibration, reversed order and selective repetition reduce full costs while preserving out-of-sample reliability.

## 7. Proposed next experiment

1. **Validate standalone durations.** Randomize true 30 s and 45 s conditional decisions in matched time blocks. Keep 1 Hz, load and the decision rule fixed. Use new controls around +4%, +5% and +6%, shams and a check for asymmetric deployment effects. Freeze the cost objective and acceptable miss-rate difference in advance. Test actual early exits in one stream and collect both pairs in a validation subset to measure carryover. Report invalid rates and alert coverage.
2. **Size the study around errors.** Under independent binomial trials, even 0/39 low alerts is insufficient. A minimum of 72 with zero alerts puts the two-sided upper limit below 5%. That minimum is fragile. For a fixed policy, 173 valid low cases with at most three alerts and 137 valid high cases with at least 119 detections give about 90% power per criterion if true rates are 1% and 90%. These marginal planning calculations do not guarantee joint success. At C’s conditional timings they require roughly 22.9 runner hours and 0.97 package kWh per policy before shams, invalids or setup. Add independent days and hosts, allow for clustering and reserve a new holdout after selection.
3. **Test portability before automation.** Start with a second workload whose successful operation is different, then compare unmodified reference and candidate artifacts with known regressions involving CPU and I/O. Use independent high-precision reference runs to label changes. Test how often the frozen rule transfers, how often it abstains and how much recalibration costs. Compare simulated faults with real code changes.
4. **Use operational evidence to decide deployment.** Record base rates, alert review time, fixes, production J/unit and affected traffic in shadow mode. Prioritize checks on high-exposure changes. Evaluate batching only after recording release timing, regression dilution and the cost of locating the offending change. Do not equate a nightly batch with multiple per-change decisions.

The remaining time after restoration could not support another complete registered follow-up block with its recovery reserve. We used it for raw replay, independent timing sensitivity, duration analysis and artifact verification. No significance-driven extension or retuning occurred.

## Reproducibility

The original 1 Hz design and the follow-up are preserved in [PROTOCOL.md](../PROTOCOL.md) and [CONFIRM.md](../CONFIRM.md). The [reproduction guide](../REPRODUCE.md) lists commands and files. Source data include original request records, native counters, full traces, attempt logs, ordered plans, frozen calibration, failure records and rollback checks. The summary tables retain separate sessions and missingness. The study is on the local branch `codex/duration-1hz-2026-12-15` based on `7c160ea`. The earlier adaptive study and raw measurements remain unchanged.
