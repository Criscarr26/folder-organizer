# Contributing

This is a personal project. Bug reports and small fixes are welcome.

## Setup

Python 3.9 or later. The program uses only the standard library; the packages below are for testing.

```bash
git clone https://github.com/Criscarr26/folder-organizer.git
cd folder-organizer
python -m venv .venv
.venv\Scripts\activate          # Windows; on macOS or Linux: source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
```

## Where things are

| Path | Contents |
|---|---|
| `organizador/scanner.py`, `classifier.py`, `rules.py` | Read the folder and decide the destination of each file |
| `organizador/planner.py`, `executor.py`, `undo.py` | Build the plan, apply it and revert it |
| `organizador/projects.py` | Find code projects and move them |
| `organizador/cli.py` | Commands and options |
| `config/` | Example rule files |
| `tests/` | Tests |

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) explains why the plan and its execution are separate.

## Changes

1. Create a branch from `main`.
2. Add a test that fails without your change. Create files only under pytest's `tmp_path`, never in the repository:
   the program would move them when it runs on its own folder.
3. Run the same checks as CI:

   ```bash
   python -m ruff check .
   python -m pytest tests --cov=organizador --cov-fail-under=85
   ```

4. If the behaviour changes, update `README.md` and `CHANGELOG.md`.
5. Open a pull request that explains the problem and how you checked the fix.

Names, messages and comments in the code are in Spanish. Keep them that way in existing modules.

By taking part you accept the [code of conduct](CODE_OF_CONDUCT.md).
