# Reproduce the control study and paper

Use the repository branch `codex/control-validity-2026-12-17` or the two downloadable archives. The repository has all the raw parts for this study and the earlier studies. The portable research archive includes the code, paper, earlier summary inputs and the derived historical Prometheus time bins. The accompanying raw archive adds this night’s original observations. For a complete historical raw audit, use the repository. No server, cluster credentials or service changes are needed for offline analysis.

## Offline replay in a fresh directory

With the downloads, first run the following in a new directory. Skip this step in a repository checkout.

```bash
python3.13 -m zipfile -e research-artifacts.zip replay
python3.13 -m zipfile -e raw-measurements.zip replay
cd replay
```

From that root, run the following. Use ordinary Python execution with assertions enabled. Keep the original ZIPs, since the archive checksums include them. Unpacking writes only to the study folder in your replay copy.

```bash
python3.13 -m venv .venv
PY="$PWD/.venv/bin/python"
"$PY" -m pip install -r requirements.lock.txt
V="$PWD/research/validity"
D="$V/study-2026-12-17"
(cd "$D" && sha256sum -c SHA256SUMS)
for z in "$D"/raw-holdout-*.zip; do "$PY" -m zipfile -e "$z" "$D"; done
"$PY" research/test_measurement.py
"$PY" research/test_statistics.py
"$PY" research/duration/test_advisor.py
"$PY" "$V/test_schedule.py" "$D"
"$PY" "$V/test_inference.py"
"$PY" "$V/replay.py" "$D"
"$PY" "$V/secondary.py" "$D"
"$PY" "$V/context.py" "$D"
"$PY" "$V/figures.py" "$D"
"$PY" "$V/verify.py" "$D"
(cd "$D" && sha256sum -c SHA256SUMS)
```

For the extended audit, run the following from the complete Git repository. This reads the compressed raw parts directly. It independently counts successful timed checkout callbacks and recomputes package energy from active and idle samples for all 1,329 full valid arms. It regenerates the Prometheus attribution bins and the overlap results. Earlier raw parts need no manual extraction.

```bash
"$PY" "$V/context.py" "$D" --raw
"$PY" "$V/verify.py" "$D"
(cd "$D" && sha256sum -c SHA256SUMS)
```

To regenerate the paper, install the optional `typst==0.15.2` Python wheel and run `"$PY" research/transfer/render.py` from the repository root. PAPER.md is the source. Link destinations in the PDF refer to the public branch. Exact file hashes can vary across platforms with different numerical libraries, fonts or renderers. Replay on the measurement host used Python 3.13.5. See manifest.json for versions and code digests.

## Reading the record

- **Design.** The protocol and 288-row plan in this directory were committed and pushed at [87c85c6](https://github.com/marten-ti/sustainable_computing/commit/87c85c62a3a749fe7aa66cefcc3ca223735713a7) before data collection. The live controller wrote the same files beneath `study`, plus `frozen.json` with the development data digest, slopes and intervention settings. The test schedule mocks actuation and verifies the full execution order. It never contacts Kubernetes.
- **Execution.** In `study`, `journal.jsonl` is the chronological event record. `calibration-results.csv` covers the scheduled holdout. `attempts.csv` and `arms.csv` also include two separate parity checks. The 1 Hz wrap-aware trace is `rapl.csv`. The two restoration records include the original scrape checks and service health. The public logs contain historical local paths and expired study tokens. Private deployment templates, current credentials, local endpoints files and executables are excluded.
- **Raw evidence.** Each `raw-holdout-*.zip` expands under `collector/results`. Match folders by run_id. Use run.json for timed boundaries, requests.csv for successful work, prometheus_raw.json for original scrapes, and summary.json for collector output. Smoke stages are outside the 290 attempted parity and holdout arms.
- **Primary results.** `pairs.csv` records natural log ratios, with duration and energy costs in seconds and package joules. `groups.csv` contains 96 temporal groups. Each profile has 12 groups per condition. Lower and upper groups use both reversed pairs, while anchor and sham use one. `estimates.csv` records adjusted and pointwise intervals for the four planned targets. The columns side, inside and close test threshold side, complete interval containment and the mean tolerance. Qualification also requires enough complete groups. Adjacent pairs of blocks use five degrees of freedom in this dataset.
- **Robustness.** `diagnostics.csv`, `leave-one-out.csv`, `reference.csv`, `anchor-contrast.csv` and `quality.json` contain effect, order, thermal, influence, reference, meter and timing diagnostics. The diagnostic intervals are pointwise. `costs.csv` contains two overlapping partitions. Sum the four trace rows for total sampled energy. Pair rows describe individual group costs within that time and should never be added to the total.
- **Secondary evidence.** `historical-*.csv` re-examines earlier decisions. `amortization.csv` combines earlier hypothetical benefit with new cost scenarios. `prometheus-events.csv` retains only UTC timestamps and event names from the Prometheus time-series database log for 15 December 12:00 to 18 December 06:14 UTC. The five retained message types, grouping rule and comparator are documented in [the audit](AUDIT.md) and context.py. The `exploratory-*.csv` files connect the 1,329 valid physical arms to those timestamps, with session labels A/B/C for the first 1 Hz study, T for the standalone transfer study and H for the new holdout. The +1 h comparison shifts event times forward. The retrospective classifications never enter prospective estimates.
- **Prior evidence.** The [duration guide](../duration/REPRODUCE.md) and [transfer guide](../transfer/REPRODUCE.md) document earlier collection and scoring. Use their original branches for byte-identical historical source. Historical data stay in their original directories.

## Collection provenance

The sealed runner uses the procedure in the [1 Hz collection guide](../duration/REPRODUCE.md). This is only for a new study on the designated idle test host. It modifies the checkout template and ServiceMonitor temporarily. Prepare a new run directory and clock, original verified dependencies and an isolated collector. Supply the verified binary and build record with a fresh status path. Copy the control protocol into the study folder and place `validity.json` from the new archive at the run root to select research/duration/validity.py. Use the job-local sampler and dedicated process group with its watchdog. Compare the live state with the private snapshots after cleanup, including deployment specifications, image identities, target health and a synthetic purchase. The included clock is historical and cannot be reused.

The final session had no interrupted measurement or protocol change. The earlier transfer startup error belongs to the previous study. See [the decision audit](AUDIT.md) for all timing anomalies and the exact boundary between planned analyses and subsequent work.
