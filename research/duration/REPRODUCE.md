# Reproduce the 1 Hz duration study

## Offline replay

Use Python 3.13 and the included requirements.lock.txt. No cluster or git credentials are needed. Work in a fresh copy. The research bundle includes the locked collector, analysis scripts and small data in research/duration/study-2026-12-15. Each raw archive expands relative to that study directory. Raw data and script locations in the recorded logs refer to the measurement host. Analysis uses the supplied relative paths.

```bash
python3.13 -m zipfile -e research-artifacts.zip replay
cd replay
python3.13 -m venv .venv
PY="$PWD/.venv/bin/python"
"$PY" -m pip install -r requirements.lock.txt
CODE="$PWD/research/duration"
D="$CODE/study-2026-12-15"
"$PY" -m zipfile -e ../raw-measurements.zip "$D"
(cd "$D" && sha256sum -c SHA256SUMS)
for z in "$D"/raw-*.zip; do "$PY" -m zipfile -e "$z" "$D"; done
"$PY" research/test_measurement.py
"$PY" research/test_statistics.py
"$PY" "$CODE/test_advisor.py"
for s in A B C; do
  "$PY" "$CODE/audit.py" "$D/$s"
done
for s in A B; do "$PY" "$CODE/analyze.py" "$D/$s"; done
"$PY" "$CODE/evaluate.py" "$D/C"
"$PY" "$CODE/aggregate.py" "$D/A" "$D/B" "$D/C" "$D"
"$PY" "$CODE/sensitivity.py" "$D"
"$PY" "$CODE/figures.py" "$D"
"$PY" "$CODE/advisor.py" advise "$D/B/study/decisions.csv" --bounds
"$PY" "$CODE/advisor.py" score "$CODE/example-pairs.json"
```

In a repository checkout the split raw archives are already in the study directory. Skip both top-level extraction commands. Verify the checksum list before recomputing files. Text and figure formatting can vary by platform. The audit verifies the plan hash, arm assignment, intervention lease and operation counters, traces and recorded recovery. The optional live `--recover` operation is unnecessary offline. Retrospective exports for failed attempts were excluded.

## File guide

- A contains calibration and blocks 1–2. B continues the same plan at blocks 3–11 after reinstallation. Each session has a full 12-block plan. Merge only the attempt inventory by planned ID. The other session's rows remain unrun locally. Block 12 was never launched. C holds a new plan and independent runs.
- Each session has controller snapshots, a clock file, build provenance, logs and a study folder. The initial environment snapshot in B was copied from A. The final session manifest lists the matching source versions. Source identifiers refer to local commits on the duration branch. Initial progress files are checkpoint messages and can lag a final arm. The append-only journal and reconciled tables take precedence.
- `study/attempts.csv` covers parity, tuning when applicable and validation. `comparison-status.csv` records full costs and validity. `prefixes.csv` contains each valid arm at each supported window. `decisions.csv` contains valid pair contrasts in log units and percentage points. Row counts across windows are dependent.
- A and B have `estimates.csv`, reference CV, selection resamples and figures. C adds `policies.csv`, `policy-summary.csv` and `paired-contrasts.csv`. The latter reports left minus right, with alert differences in fractions. C prefix rows shorter than 45 s are diagnostic only. The exploratory files, order.csv, replication.csv and mechanism.csv come from sensitivity.py.
- Study-wide `integrity.csv`, `periods.csv`, `diagnostics.csv`, `costs.csv`, `break-even.csv`, `planning.csv`, deployment-sensitivity.csv and the advisor JSON files support the report. Fractions use 0–1 unless a field ends in pct. A zero denominator in the economic model gives infinite payback. In planning.csv a maximum of −1 or a minimum above n means the target cannot be certified.
- Each raw part holds original per-attempt request rows, available counter series, run and summary data, interval files, smoke results and console logs. The direct continuous trace is `study/rapl.csv`. Local journal tokens are expired random identifiers for benchmark settings. No live kubeconfig, writable variant, private deployment snapshot or service credential is needed.

## New collection on the dedicated deployment

The live code is specific to the authorized, dedicated Online Boutique host. It patches one ServiceMonitor and a checkout template. Do not execute it from arbitrary pull requests. Preserve existing directories and ensure an idle exclusive runner, working MicroK8s context, one package with accessible powercap and coretemp sensors, healthy original services, 5 s Kepler scrape and verified rollback permissions. Run without Python optimization because the collector uses assertions. This is a new experiment with new plans and deadlines, not an offline reproduction.

Create a new RUN directory with study, collector/research and a private preflight directory. Copy pipeline.py, locustfile.py, requirements.lock.txt and research/experiment.py under collector. Supply endpoints.json with keys host, prometheus and locust using verified internal URLs and an absolute binary path. Set clock.json with start_epoch, deadline_epoch, boot_id and deadline_monotonic using the current boot ID and time.monotonic() plus the remaining seconds. The helper research/adaptive/checkout/build.py RUN prepares the pinned variant. This campaign reused the previously built digest-verified binary and build record. Never reuse a previous lease or status directory.

```bash
cp "$CODE/PROTOCOL.md" "$RUN/study/"
touch "$RUN/design.ready"
setsid "$PY" "$CODE/control.py" "$RUN" sample </dev/null >"$RUN/sampling.log" 2>&1 &
sleep 4
setsid "$PY" "$CODE/run.py" "$RUN" </dev/null >"$RUN/session.log" 2>&1 &
pid=$!
echo "$pid" > "$RUN/run.pid"
wait "$pid"
test -f "$RUN/clean" && touch "$RUN/sampling.done"
```

The wrapper validates the smoke stages and registers a watchdog before applying the temporary changes. Confirm restoration.json, monitor-restored.json and synthetic checkout health. A failure during setup requires inspecting the logs and deployment state. Use control.py RUN restore only for that same job and registered cluster. For B, continue.json specified start_block 3 with A’s frozen settings, calibration and exact plan copied into study. For C, followup.json selected confirm.py with the original frozen calibration, a new deadline and the follow-up protocol. Do not reuse the K values on a different deployment without calibration.
