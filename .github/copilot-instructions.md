# Instructions for coding assistants

Automatic folder organizer: a Python CLI that sorts files by type and
gathers code projects into a single folder.

## Project rules

- **No dependencies.** Standard library only (`argparse`, `logging`,
  `hashlib`, `shutil`, `pathlib`), Python 3.9+. Do not add third-party
  packages: on the original computer `pip` sits behind a proxy that breaks
  TLS, and "clone and run" is a requirement, not a preference.
- **Nothing is deleted.** Duplicates go to `_Duplicados`. There is no
  delete policy and none should be added.
- **Only `executor.py` writes to disk.** If a new function needs to move or
  delete something, it goes there.
- **Deciding and executing are separate.** `planner` builds an
  `OrganizePlan`; `executor` applies it. `--dry-run` builds the same plan and
  does not run it, so the simulation cannot drift from the real run. Do not
  add `if dry_run` branches to the decision logic.
- **The commands in `cli.py` are thin:** they assemble and print. Any new
  decision goes to `planner` or `projects`.

## Style

- Comments, docstrings and messages in English. Keep the Spanish names that
  are part of the tool's interface: the module and function names, the
  category folders (`Documentos`, `Otros`, `_Duplicados`, ...) and flags such
  as `--solo-clasificados`.
- Comments explain *why*, not *what*. If they document a real case that
  failed, mention it.
- Type annotations on public signatures. `from __future__ import annotations`
  in every module.
- Immutable dataclasses (`frozen=True`) for domain data.

## Tests

```bash
python -m pytest tests -q
```

- Tests assert on the resulting file tree (`helpers.tree`), not on the log.
- `helpers.write` uses the file name as the default content, so two
  different files do not end up as duplicates by accident.
- Everything goes in `tmp_path`. No network and no real folders.
- Any change in how files are moved needs a test that fails before the
  change.

## Before calling something done

- `python -m pytest tests -q` is green.
- `python main.py --help` works with the system Python, without a virtual
  environment.
- If the CLI behavior changes: update `README.md`, `CHANGELOG.md` and
  `docs/`. Documentation that describes modules that no longer exist is
  worse than no documentation.
