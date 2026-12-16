# From the lab to a reusable energy check

## What travels

A useful boundary is the **verified pair**. A trusted runner builds and activates a reference and candidate, executes equal work profiles, verifies both, then returns energy and successful work per arm. The scorer sees only these numbers and identifiers. It can compare checkouts, compilations or processed records as long as a unit means the same thing on both sides. A lower joules-per-unit metric can hide lost functionality or unacceptable latency, so keep ordinary correctness, output-equivalence, throughput and latency gates.

| Layer | Current dependency | What another team must provide |
| --- | --- | --- |
| Workload | locustfile.py issues five Online Boutique operations and checks HTML markers | Load driver, input mix, success oracle, quality limits and a timestamped unit of work |
| Deployment | deployment.py uses MicroK8s, one checkout replica, hostPath mounts and Go control leases | Immutable build IDs and symmetric prepare, activate, verify, reset and restore operations |
| Environment | campaign.py pins 11 application pods in online-boutique and a single node | Exclusive runner lease, readiness checks, hardware and software fingerprint and reset detection |
| Energy | experiment.py uses Kepler package counters and 11 pod series. control.py reads Intel powercap | Meter identity, physical boundary, synchronized energy deltas, sampling and gap checks, full job costs |
| Calibration | K SHA-256 calls in checkout | Independent labelled controls near both sides of the target and shams. A different mechanism tests transfer |
| Analysis | advisor.py reads CSV or JSON with no cluster client | Criteria and matched pairs from one context. Retain the attempt ledger for coverage and costs |

The original pipeline.py rejects regression variants. The lab controller varies a dose inside one build. A production code comparison must switch actual versions and verify the build that served each request. Changing versions can introduce rollout and cache effects absent here. Never expose the local intervention mechanism to user traffic.

## Smallest useful integration

1. Keep a versioned performance profile per SUT, workload, hardware, software stack and meter configuration. On a dedicated runner, randomize AB or BA, apply identical reset and warm-up, run both arms and record every attempt. Put readiness, reset, failures, telemetry continuity, identity, useful-work semantics and changes to the profile into the validity check. Use a single exclusive lock around the paired decision and restore on every exit.
2. Run `advisor.py score pairs.json`. With one pair, a result above 4% asks for a fresh reversed pair. Append it and score again. With a first change at or below 4%, exit with no alert. These are experimental defaults at 1 Hz. `alert` requests review. `repeat` is unfinished. `abstain` is inconclusive. The CLI returns code 2 for invalid input. A zero exit code alone says nothing about a regression. The score is a measured threshold crossing and has no per-PR guarantee.
3. For an advisory GitHub Actions trial, copy energy-advisory.yml.example into .github/workflows and keep advisor.py in the same trusted repository. The caller passes a serialized JSON array as `pairs` and reads the `result` output. This example handles scoring on a hosted runner. The caller still owns collection and scheduling a repeat. Only accept trusted workflow revisions and measurement artifacts. Isolate the workload from control credentials and prevent untrusted code from reaching the persistent benchmark host. Keep PR reporting advisory until independent validation succeeds. See [reusable workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows) and [GitHub runner security](https://docs.github.com/en/actions/reference/security/secure-use).

The sample in example-pairs.json uses **synthetic** inputs solely for interface testing. A always denotes reference, B candidate, regardless of execution order. Each pair ID must be unique. Context should hash the workload, pair of build IDs, runner configuration, measurement boundary, load, warm-up, seconds, seed and sampling rate, excluding order. The adapter is responsible for matching this hash against the approved profile. Software that simply claims validity cannot establish meter integrity.

## Calibration with user criteria

```bash
python3 research/duration/advisor.py advise controls.csv \
  --threshold 5 --ceiling .05 --detection .8 --minimum 30 \
  --objective joules --max-seconds 300 --max-joules 13000 --bounds
```

This example uses illustrative budgets on average pair costs. Input fields are group, condition (low or high), seconds, effect_pct, wall_s_projected and package_j_projected. Use identical groups at each duration. The study's A and B decisions.csv files implement the interface. Supply independently calibrated labels that straddle the chosen threshold. Moving the threshold outside the calibrated range requires new controls. Never derive labels from a pair’s own measured outcome.

The offline selector checks reliability at the candidate and every longer observed window, then filters on cost and minimizes energy or time, breaking ties toward the shorter duration. With `--bounds`, upper low and lower high two-sided 95% exact endpoints replace point estimates. Budget filters apply to the choice itself. A missing class, mismatched groups or invalid measurement cannot produce a recommendation. The input is valid-only, so separately inspect invalid attempts and costs before a decision. A winner is a candidate for a fresh, fixed validation. Screening on many windows gives no simultaneous guarantee.

Automate only one further step initially. Wrap a team's existing driver to generate matched traces from the longest feasible run, score the grid offline and reserve independent runs for the selected policy. Freeze the profile, then invalidate it on hardware, workload or telemetry changes and monitor fresh shams for drift. If no setting qualifies, abstain and report which constraint failed. Only after transfer to a second workload should a team invest in a general experimentation service or online parameter search.
