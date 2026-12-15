# Adaptive campaign reproduction

Use the attached protocol retained as START-HERE.md and the checked-in baseline plan. Keep existing campaign directories immutable when collecting another dataset. The only configured target for this implementation is the dedicated single-node MicroK8s Online Boutique benchmark installation.

## Re-analyze the recorded run

Set RUN to the recorded run directory in manifest.json. The repository checkout provides the code below. Install the pinned requirements in a Python 3.13 environment equivalent to the recorded manifest.

```bash
PY=/absolute/path/to/venv/bin/python
RUN=/path/from/manifest
A=research/adaptive
"$PY" research/test_measurement.py
"$PY" research/test_statistics.py
"$PY" "$A/test_adaptive.py"
"$PY" "$A/analysis.py" "$RUN"
(cd "$RUN/study" && "$PY" "$OLDPWD/research/adaptive/study.py" score)
```

For offline analysis on another machine, copy the recorded study directory and clock.json into a fresh RUN directory. Unpack raw-measurements.zip there to create collector/results. The research-artifacts archive contains the committed study files and integrity manifest, and is delivered beside the raw measurement archive.

## Collect with an idle dedicated deployment

Save the original checkout deployment in RUN/preflight/checkout-deployment.private.json using the exact benchmark context and namespace. Record the boot ID and monotonic deadline in RUN/clock.json. Populate RUN/study with START-HERE.md, study.py and the supplied baseline-plan.csv. From the pinned repository revision, copy pipeline.py, locustfile.py and requirements.lock.txt to RUN/collector, and research/experiment.py to RUN/collector/research. Run the existing smoke command from the isolated collector with the locked Locust executable and validated private ClusterIP endpoints. Save all raw output and use the explicit three-user gate.

```bash
A=/absolute/path/to/repo/research/adaptive
"$PY" "$A/campaign.py" dry-run --run "$RUN" --host "$SHOP_HOST" --prometheus "$PROMETHEUS_URL" --locust "$LOCUST"
setsid "$PY" "$A/watchdog.py" "$RUN" > "$RUN/watchdog.log" 2>&1 < /dev/null &
"$PY" "$A/campaign.py" baseline --run "$RUN" --host "$SHOP_HOST" --prometheus "$PROMETHEUS_URL" --locust "$LOCUST"
"$PY" "$A/campaign.py" adaptive --run "$RUN" --host "$SHOP_HOST" --prometheus "$PROMETHEUS_URL" --locust "$LOCUST"
"$PY" "$A/deployment.py" restore "$RUN"
"$PY" "$A/package_trace.py" "$RUN"
"$PY" "$A/analysis.py" "$RUN"
```

Give the baseline and adaptive controller their own process groups with the same PID recorded in RUN/baseline.pid and RUN/adaptive.pid for the detached watchdog. The adaptive controller builds the pinned upstream code and registers restoration before changing the checkout deployment. It invokes the supplied selection and scoring commands in RUN/study, verifies the frozen hashes and restores the original template before returning. Use the same context and node where the saved original deployment was captured.

## Artifact inventory

- REPORT.md and figures summarize the estimates, uncertainty and study limitations.
- baseline-plan.csv, baseline-results.csv, selection.json, selection-hashes.json, simulation.csv, test-plan.csv and test-results.csv describe the registered adaptive stages when reached.
- calibration-results.csv and calibration.json retain tuning separately. parity.json describes the K=0 gate.
- journal.jsonl, run-attempts.csv, decisions.csv, policies.csv, paired-policy-differences.csv and score.txt record attempts and decisions.
- baseline-metrics.csv, baseline-cv-ratios.csv, baseline-drift.csv and baseline-long-bins.csv support the duration analysis.
- package-trace.csv, trace-raw, trace-integrity.json, job-cost-periods.csv and break-even-scenarios.csv support the cost analysis.
- raw-measurements.zip contains the original collector artifacts, including requests.csv, native Prometheus samples, timed-window data and console logs. The failed test run has a separately labeled retrospective export from its exact recorded interval.
- incident.md and incident-evidence.json describe the service restarts that stopped the test. The read-only incident_audit.py can reproduce the evidence retrieval on the benchmark host while historical Prometheus and journal records are retained.
- SHA256SUMS verifies the files in the local commit. The separate raw-measurements archive has its own checksum in the list.
