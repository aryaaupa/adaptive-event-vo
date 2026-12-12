# Working on the experiments

Install with `python -m pip install -e '.[release]'`, then run `python -m unittest discover -s tests -v`. Tests use generated fixtures and do not download sensor data.

Keep the original protocols and result files as historical records. A new estimator, controller or calibration needs a new protocol and output directory. Fit parameters on development data; label any interval used during debugging accordingly. Do not turn a short successful segment into a whole-clip accuracy claim.

Put recordings and converted clips in `data/`, and temporary runs in `outputs/`. Commit selected summaries with their input/configuration/code fingerprints. The dataset's license is separate from the code license.

Useful checks before a change is ready:

```bash
python -m unittest discover -s tests -v
git diff --check
python scripts/build_release.py --output-dir dist/release
```

Report a failure with the command, protocol, input hash, package versions and relevant trace rows. Small reproducible cases are more useful than a screenshot of a trajectory.
