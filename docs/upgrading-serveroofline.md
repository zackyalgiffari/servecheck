# Upgrading ServeRoofline

ServeRoofline is not on PyPI, so ServeCheck installs it from GitHub, pinned to one commit. A weekly CI job opens an
issue when upstream has new commits.

1. Read the upstream changes: `https://github.com/ymoslem/ServeRoofline/compare/<pinned>...<new>`. Look for changed
   function signatures (`predict`, `calibration`, `load_model`), new or renamed GPUs in `GPUS`, and changes to the
   reference error table.
2. Change the commit in both places:
   - `backend/pyproject.toml`: the `serveroofline @ git+https://github.com/ymoslem/ServeRoofline@<commit>` dependency;
   - `backend/servecheck/config.py`: `SERVEROOFLINE_COMMIT`, which reports show.
3. `cd backend && uv lock --upgrade-package serveroofline && uv sync`.
4. Run the checks: `make lint test`. A new GPU key needs adding to the adapters that sell it; a renamed one needs
   renaming there too, or `Provider.offer()` will reject its offers at refresh.
5. Run `make eval` and compare with [accuracy.md](accuracy.md). Update the table there with the new numbers and commit.
6. Note the upgrade, and any change in accuracy, in `CHANGELOG.md`.

If ServeRoofline's pinned dependencies (numpy, scipy, scikit-learn, xgboost) change, check that they still have
`cp312` wheels for both `x86_64` and `aarch64` on Linux, or the multi-arch image build will fail.
