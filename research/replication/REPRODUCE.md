# Reproduce the daytime study

Use branch `codex/daytime-replication-2026-12-18` or the two downloadable archives. The repository retains historical measurements. The portable archives include the daytime measurements and the historical tables and figures used here. All commands below run offline after dependency installation. They require no cluster access. Use a fresh copy since the analysis rewrites derived files.

## Prepare a copy

For the downloads, extract both archives into the same empty directory. Skip this step if using a repository checkout.

```bash
python3.13 -m zipfile -e research-artifacts.zip replay
python3.13 -m zipfile -e raw-measurements.zip replay
cd replay
```

From that root, run the following using ordinary Python with assertions enabled. Keep the two original raw parts inside the study directory.

```bash
set -eu
python3.13 -m venv .venv
PY="$PWD/.venv/bin/python"
"$PY" -m pip install -r requirements.lock.txt
N="$PWD/research/replication"
D="$N/study-2026-12-18"
(cd "$D" && sha256sum -c SHA256SUMS)
"$PY" "$N/verify.py" "$D"
for z in "$D"/raw-replication-*.zip; do "$PY" -m zipfile -e "$z" "$D"; done
"$PY" research/test_measurement.py
"$PY" research/test_statistics.py
"$PY" research/duration/test_advisor.py
"$PY" research/validity/test_inference.py
"$PY" "$N/test_replication.py"
"$PY" "$N/test_reliability.py"
"$PY" "$N/replay.py" "$D"
"$PY" "$N/compare.py" "$D"
"$PY" "$N/figures.py" "$D"
"$PY" "$N/verify.py" "$D"
(cd "$D" && sha256sum -c SHA256SUMS)
```

To rebuild the manuscript, install the optional Typst wheel and use the repository-relative source. The direct Markdown download is adapted for reading outside the repository.

```bash
"$PY" -m pip install typst==0.15.2
"$PY" research/transfer/render.py "$PWD/rebuilt.pdf"
cmp PAPER.pdf rebuilt.pdf
```

The recorded environment was Python 3.13.5 on Linux x86-64. [manifest.json](study-2026-12-18/manifest.json) lists versions, CPU and digests of the frozen execution files. Font, platform and library differences can change figure, PDF or floating-point hashes. Keep the pristine files for comparison. The checker verifies the exact files, including figure bytes.

## How to audit the decision

- The [protocol](PROTOCOL.md), all three assignment files, [schedule generator](schedule.py) and [runner](../duration/replication.py) were committed at [3505c22](https://github.com/marten-ti/sustainable_computing/commit/3505c2212e0cfd0fae33860429b1097bf9e229ad). The program regenerated and checked assignments against the committed bytes. The study copy includes the protocol, schedule digests, frozen settings and original live results. The [inference module](../validity/inference.py) was reused unchanged. The mock tests exercise pass and fail branches without contacting the cluster.
- Under `study`, read `frozen.json`, `journal.jsonl`, `calibration-results.csv`, `gate.json` and `validation-results.csv` in that order. The gate refers to the hash of the actual input. Its own digest and the immediate decision to withhold validation appear in the journal. `not_run` identifies unused planned positions. There are no short-job observations. `progress.md` tracks completion of calibration blocks only.
- Each raw ZIP expands below `collector/results`. Match folders by run_id. The three stock smoke folders and their gate sit outside the instrumented run inventory. In each measured folder, `run.json` records timing and requests, `requests.csv` gives timed completions, `prometheus_raw.json` gives native scrapes, and `summary.json` records collector output. `study/rapl.csv` is the continuous direct trace. The public logs contain historical local paths and expired study activation identifiers. Private deployment templates, credentials and executable binaries are excluded.
- [replay.py](replay.py) audits chronology, identity, status, changes of dose and the gate. It uses the common extractor’s full-duration row for each physical run. It recounts successful timed checkout callbacks and reconstructs both energy estimates. It retains all planned pairs, including unused positions. The [conditional scoring code](reliability.py) has synthetic tests and runs only for eligible data. No duration or payback table is generated here.
- `attempts.csv` and `arms.csv` include one parity run, 144 calibration runs and 24 monitoring runs. `pairs.csv` gives natural log ratios and gross pair costs. `calibration-blocks.csv` has 48 rows. `estimates.csv` contains 98.75% and pointwise 95% limits. The side, inside and close columns check threshold side, interval limits and point tolerance. `diagnostics.csv` uses pointwise limits and `above` counts calibration estimates strictly over 5%. See `reference.csv`, `leave-one-out.csv`, `quality.json` and `costs.csv` for secondary checks. The total row already includes every trace component.
- `prometheus-events.csv` preserves only UTC timestamps and event names for block write start/completion, checkpoint creation/completion and compaction during collection. The 17 messages form four episodes. `probe-pairs.csv` contains assigned candidate/reference percentages and oriented target/partner log ratios. Slots 1, 2 and 3 indicate before, center and after. Target and partner watts in that table are attributed to the Prometheus pod. `probe-contrasts.csv` has one adjusted contrast per event and `probe-summary.csv` has the four metric summaries.
- [compare.py](compare.py) reads the earlier [arm table](../validity/study-2026-12-17/study/arms.csv) for the exploratory decomposition in `session-comparison.csv`. The figures also use the earlier estimate and group tables. [verify.py](verify.py) independently reconstructs block effects from arm means, checks the event contrasts, source and raw inventory, and confirms recovery. The [report](REPORT.md) documents assumptions and anomalies.

The public clock is historical. The live runner temporarily changes checkout and monitoring and is specific to the designated test host. Offline reproduction never invokes it against a deployment. A future study needs new calendar slots, a fresh time budget and a separate frozen schedule. For earlier methods and complete historical replay use the original [control study](../validity/REPRODUCE.md) and [duration study](../duration/REPRODUCE.md) revisions.
