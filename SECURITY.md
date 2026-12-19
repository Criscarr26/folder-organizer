# Security

## Reporting a vulnerability

Do not publish the details in an issue. Open an issue that only says that you found a security problem, and the
maintainer will arrange a private way to send the details. This is a personal project maintained in free time, so
there is no guaranteed response time.

Only the latest version of the `main` branch receives fixes.

## What the program does with your files

- It works on your computer, uses only the Python standard library and opens no network connections.
- `--dry-run` shows the complete plan without touching anything.
- It does not overwrite: a name conflict gets a new name.
- Duplicates go to a quarantine folder instead of being deleted.
- `undo` moves the files inside the category folders back to the parent folder. It recognizes those folders by name and
  keeps no record of each run, so check `undo --dry-run` first if you had folders with the same names before.

It runs with your own permissions, so it can move any file that you can move. Review the plan with `--dry-run` before
you use it on an important folder, and keep a backup.
