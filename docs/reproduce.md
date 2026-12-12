# Reproducing the study

The source checkout is the recommended entry point. It contains protocols, selected results and the scripts used to build the figures. The wheel supports the CLI; benchmark protocols and sensor recordings remain explicit inputs.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[release]'
python -m unittest discover -s tests -v
adaptive-event-vo validate-research
```

## Published follow-up

The frozen cost model is already embedded in the protocol. No fitting is required to run the published comparison. The preparation step downloads about 1.5 GB once and reuses valid cached archives.

```bash
python scripts/prepare_research_data.py --protocol configs/budget_protocol.json \
  --output-dir data/budget_study

adaptive-event-vo benchmark --protocol configs/budget_protocol.json \
  --data-dir data/budget_study --output-dir outputs/budget_study

adaptive-event-vo audit --benchmark-dir outputs/budget_study \
  --data-dir data/budget_study --output-dir outputs/budget_audit \
  --methods fixed_25ms adaptive budgeted
```

The original experiment and its capture commands are retained in [Week 5](week5.md). Original per-window development traces are required to refit the model; they can be regenerated with that earlier protocol. The checked-in calibration records the exact historical timing inputs used for this release. Recalibrating on a new host creates a new model/protocol, rather than reproducing the published policy unchanged.

## Original-study audit and figure capture

To regenerate the audit of the original comparison, first reproduce its raw output directory using the Week 5 commands. Then:

```bash
adaptive-event-vo audit --benchmark-dir outputs/research_test \
  --data-dir data/research --output-dir outputs/baseline_audit
python scripts/capture_extension_results.py
```

The capture script checks protocol/code fingerprints and complete policy coverage. It also verifies that both audits refer to the selected benchmark files and unchanged window traces before writing results. For a baseline saved elsewhere, pass `--baseline-benchmark-dir PATH` with its matching `--baseline-audit-dir PATH`. `results/` contains compact summaries; full window rows, independent map poses and aligned primary trajectories remain in `outputs/`.

## Release files

Use a new or empty output directory for each build. The builder rejects an existing build directory so old wheels or unrelated files cannot enter the asset list. To rebuild, choose another `--output-dir`; earlier artifacts are left intact.

```bash
python scripts/build_release.py --output-dir dist/release
python scripts/check_install.py \
  --wheel dist/release/adaptive_event_vo-0.9.0-py3-none-any.whl \
  --output outputs/clean_install.json
```

The install check creates a temporary virtual environment without system packages, installs the wheel and dependencies, changes out of the checkout, and runs the installed validation/demo commands. It rejects an import from the working tree. The release workflow repeats this check on the committed snapshot before uploading a wheel, source distributions, the research note/talk and SHA-256 checksums.

Timing and forecast results vary with hardware, package versions and system load. Source arrays, protocol parameters and code fingerprints are recorded; bit-identical PDFs/wheels or identical timing are not promised. Energy and hardware capture-to-output latency are not measured. Raw datasets retain their own license and are not bundled with the software release.
