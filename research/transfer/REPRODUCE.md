# Reproducing the workload-transfer study

Use the repository branch codex/workload-transfer-2026-12-16 or unpack the research-artifacts archive and place the contents of raw-measurements.zip at the same root. Work in a fresh directory. Both distributions contain the scripts, the exact controller, processed tables, checksums and measured data when the raw parts are present. The first setup, which stopped before the first experimental arm, is retained separately under initial-setup.

## Replay offline

Python 3.13 with the repository requirements reproduces the recorded analysis. The installed package versions, machine details and collector source hashes appear in manifest.json. The original host paths in journals are provenance. The replay uses paths relative to the supplied data directory.

```bash
python3.13 -m venv .venv
PY="$PWD/.venv/bin/python"
"$PY" -m pip install -r requirements.lock.txt
T="$PWD/research/transfer"
D="$T/study-2026-12-16"
(cd "$D" && sha256sum -c SHA256SUMS)
for z in "$D"/raw-main-*.zip; do "$PY" -m zipfile -e "$z" "$D"; done
"$PY" research/test_measurement.py
"$PY" research/test_statistics.py
"$PY" research/duration/test_advisor.py
"$PY" "$T/test_schedule.py" "$D"
"$PY" "$T/test_analysis.py"
"$PY" "$T/analysis.py" "$D"
"$PY" "$T/sensitivity.py" "$D"
"$PY" "$T/figures.py" "$D/study"
(cd "$D" && sha256sum -c SHA256SUMS)
```

The last comparison checks the equivalence of regenerated files. Different platforms, fonts or dependency versions may change PNG or floating-point serialization. The schedule test uses a mock execution and no network or Kubernetes calls. The main audit compares the frozen assignments, statuses, build activation and dose counts with recorded traces. The separate `--recover` option is for use on the original collector only when a failed request interrupted the native metric export. It never makes a failed run valid.

To rebuild the optional paper PDF, install the Python package typst==0.15.2 and run `python research/transfer/render.py` from the repository root. The Markdown manuscript is the source. Its relative links to older reports resolve in the complete Git repository.

## Reading the evidence

- `study/plan.csv`, `study/characterization-plan.csv`, `study/frozen.json` and `study/PROTOCOL.md` preserve the planned conditions. The labels low and high identify the **smaller and larger K settings**. They never assign a true threshold class to a measured observation.
- `study/journal.jsonl`, `study/attempts.csv` and the results tables preserve execution, temperature, power, readiness and missingness. Join by id. Full group costs use the start/end journal boundaries and continuous `study/rapl.csv`.
- `study/arms.csv` has the observed duration and concurrency. The collector stores start and end times in run metadata, successful completion rows in requests.csv, and original Kepler data in prometheus_raw.json under each raw directory. Files are grouped into independently extractable zip parts. Use the main parts only for the main study.
- `study/pair-log-ratios.csv` stores natural logs of candidate divided by reference for the metric columns, with raw seconds and joules for cost. `study/calibration-estimates.csv` reports independent 60 s controls. `study/reference.csv` uses references from complete four-arm validation decisions. Order, phase and temperature correlations are descriptive.
- `study/decisions.csv` has one record per policy per independent decision. The direct-counter check re-evaluates both the repeat and alert decisions. Conditional costs are replayed from observed pairs. The effect for the always policy uses both log ratios and avoids outcome-dependent selection.
- `study/policy-summary.csv` reports exact intervals, coverage and means by dose and workload. The mix rows use the experimental mixture. Rates are fractions. `study/contrasts.csv` uses whole-block resampling and matched decisions. Log-effect differences are multiplied by 100. Alert differences are percentage points. Cost units are package J and seconds. The interaction is the 45-minus-30 difference at three users minus that difference at one.
- `study/break-even.csv` holds conditional scenarios. No positive calibration means no detection-based payback estimate. An uncertain positive calibration is explicitly flagged. The expected cost model uses per-dose measured costs including failures. The adverse and favorable bounds vary detection alone with the remaining inputs fixed. No field estimates facility electricity or carbon savings.
- The exploratory CSVs record matched 30 s prefix comparisons, leave-one-block-out contrasts, policy concordance and incremental payback. These secondary checks were added after seeing results.
- `study/periods.csv` covers parity, characterization and validation. `study/quality.json` covers the continuous main trace. `study/restoration.json` and `study/monitor-restored.json` record cleanup. Private deployment snapshots, access settings and executable binaries are excluded.

## Collection provenance

The original controller is committed at 30e92ef, following design commit 0fdd17b. See [the registered protocol](PROTOCOL.md) and [the underlying collection guide](../duration/REPRODUCE.md) for the idle dedicated host, private inputs, process-group watchdog, deadline and rollback requirements. The workload runner uses the duration entry point with transfer.json in an isolated run directory, PROTOCOL.md copied into study, a new collector and a fresh variant status directory. The transfer marker selects research/duration/workload.py. Settings are frozen there and the lease is verified on each arm. The adaptive campaign method defaults to three users for old plans and honors explicit users in this schedule. The other campaigns are not re-executed.

The startup controller initially passed duplicate timestamp fields to the journal. Both monitor and checkout restoration were verified, the timestamp was renamed, and an isolated retry used byte-identical plans and the original deadline. Files under initial-setup document the event. The archived statuses refer to the measurement host at study time. Offline replay does not query the live system.
