# Locust Web UI Bundle Patch Rollback Guide

This directory contains a Locust runtime patch that does two separate things:

1. It monkey-patches `locust.stats.StatsEntry` in memory so Locust can expose `max_content_length`.
2. It rewrites the installed Locust Web UI JavaScript bundle so the Live Statistics table can render `Max size (bytes)`.

Because the Web UI bundle patch modifies files inside the installed Locust package, rollback must cover both the repository code and the Locust installation.

## What Needs To Be Rolled Back

The Web UI bundle patch is triggered from `locustfile.py` during Locust startup.

- Repository-side trigger:
  - `caredio_backend/locust_test/locustfile.py`
- Installed package files that may have been modified at runtime:
  - `<python env>/Lib/site-packages/locust/webui/dist/assets/src-*.js`
  - On Linux/macOS, the equivalent path is usually `<python env>/lib/pythonX.Y/site-packages/locust/webui/dist/assets/src-*.js`

If only the installed bundle is restored but `locustfile.py` still contains the patch hook, the next Locust run will patch the bundle again.

## Full Rollback Procedure

### 1. Stop all running Locust processes

Make sure no Locust master/worker/web UI process is still running before restoring files.

### 2. Revert the repository patch trigger

Remove or disable the runtime patch entry point in `locustfile.py`.

Rollback targets:

- Remove or disable `_patch_webui_bundle_add_max_size_column()`
- Remove or disable `_patch_stats_entry_max_content_length()` if `max_content_length` is no longer needed
- Remove or disable the `@events.init.add_listener` hook that calls those patch functions

If you use Git, the usual rollback is to revert the relevant commit or restore the previous version of `locustfile.py`.

### 3. Restore the installed Locust package files

The safest rollback is to reinstall Locust in the same Python environment that runs the load test.

Example commands:

```bash
pip uninstall -y locust
pip install locust
```

If you need to restore the exact version already in use, reinstall that pinned version instead:

```bash
pip uninstall -y locust
pip install "locust==<current-version>"
```

If the environment is disposable, recreating the virtual environment is even safer than trying to hand-edit the bundle files.

### 4. Verify that the bundle is clean

Locate the installed Locust package path:

```bash
python -c "import locust, pathlib; print(pathlib.Path(locust.__file__).resolve().parent)"
```

Then inspect the bundle directory and confirm that `maxContentLength` is no longer present in `src-*.js`.

Example check:

```bash
python - <<'PY'
import locust
from pathlib import Path

assets = Path(locust.__file__).resolve().parent / "webui" / "dist" / "assets"
for path in assets.glob("src-*.js"):
    text = path.read_text(encoding="utf-8")
    print(path.name, "maxContentLength" in text)
PY
```

Expected result:

- All printed values should be `False`

### 5. Start Locust once and verify the UI

Run Locust after the rollback and confirm:

- The Live Statistics table no longer shows `Max size (bytes)`
- Startup logs do not print `patched Web UI bundle with max size column`

If the column reappears, the repository-side patch hook is still active somewhere.

## Temporary Rollback vs Full Rollback

Temporary rollback:

- Reinstall Locust only
- Effect: removes the modified JavaScript bundle for the current environment
- Limitation: the next Locust run will patch the bundle again if `locustfile.py` still contains the runtime patch hook

Full rollback:

- Revert `locustfile.py`
- Reinstall Locust in the active environment
- Effect: removes both the trigger and the modified bundle

## Recommended Operational Practice

If this patch remains in use, treat the active virtual environment as mutable test infrastructure.

- Do not assume `site-packages/locust/webui/dist/assets` remains pristine after a test run
- When debugging strange Web UI behavior, verify the bundle contents before assuming a Locust regression
- If multiple engineers share the same environment, document whether the environment currently contains the patched bundle

## Safer Long-Term Alternative

If rollback complexity becomes a recurring problem, move away from direct Web UI bundle rewriting.

Safer options:

1. Export max payload size to CSV/JSON and visualize it outside the built-in Locust UI.
2. Keep the StatsEntry patch but stop modifying the installed JavaScript bundle.
3. Use a disposable virtual environment dedicated to this customized Locust setup.