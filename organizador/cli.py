"""Command line interface.

The commands only assemble pieces and print: the logic lives in the domain
modules. It uses `argparse` from the standard library so the organizer works
with any Python 3.9+ without installing dependencies.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import reporting
from .classifier import FileClassifier
from .duplicates import DuplicatePolicy
from .executor import PlanExecutor
from .logging_setup import setup_logging
from .planner import OrganizePlanner
from .projects import ProjectCandidate, ProjectDetector, ProjectMover
from .scanner import FileScanner, ScanFilter, ScanMode
from .settings import Settings, load_dotenv, load_ruleset, write_default_config
from .undo import UndoPlanner, remove_empty_folders, undo_scan_filter

EXIT_OK = 0
EXIT_ERROR = 1


# --------------------------------------------------------------------------- #
# Building the parser
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="organizador",
        description="Sorts files by type and gathers your projects into one folder.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    organize = subparsers.add_parser(
        "organize", help="Moves files into subfolders by type."
    )
    _add_shared(organize)
    organize.add_argument("--path", type=Path, default=Path("."), help="Folder to sort.")
    organize.add_argument(
        "--mode", choices=[mode.value for mode in ScanMode], default=ScanMode.LOOSE.value,
        help="'loose': only the loose files in the root (default). "
             "'per-folder': walks the tree and sorts each folder internally.",
    )
    organize.add_argument(
        "--duplicates", choices=[policy.value for policy in DuplicatePolicy],
        default=None,
        help="What to do with repeated files. 'quarantine' (default) moves them "
             "to _Duplicados; nothing is ever deleted.",
    )
    organize.add_argument(
        "--solo-clasificados", action="store_true",
        help="Leaves files whose extension is not in the rules where they are, "
             "instead of sending them to Otros/. Useful in folders where documents "
             "live next to things that must not move (icons, dependencies, code).",
    )
    organize.add_argument("--report", type=Path, default=None, help="Saves a Markdown report.")
    _add_apply_flags(organize)
    organize.set_defaults(handler=cmd_organize)

    analyze = subparsers.add_parser(
        "analyze", help="Shows how the files would end up, without moving anything."
    )
    _add_shared(analyze)
    analyze.add_argument("--path", type=Path, default=Path("."), help="Folder to analyze.")
    analyze.add_argument(
        "--mode", choices=[mode.value for mode in ScanMode], default=ScanMode.LOOSE.value
    )
    analyze.add_argument("--limit", type=int, default=5, help="Examples per category.")
    analyze.set_defaults(handler=cmd_analyze)

    find_projects = subparsers.add_parser(
        "find-projects", help="Lists the folders that look like code projects."
    )
    _add_shared(find_projects)
    find_projects.add_argument(
        "--path", type=Path, action="append", default=None,
        help="Folder to search. Can be repeated.",
    )
    find_projects.set_defaults(handler=cmd_find_projects)

    move_projects = subparsers.add_parser(
        "move-projects", help="Moves projects into a single folder."
    )
    _add_shared(move_projects)
    move_projects.add_argument(
        "--path", type=Path, action="append", default=None,
        help="Folder to search for projects. Can be repeated.",
    )
    move_projects.add_argument(
        "--project", type=Path, action="append", default=None,
        help="Moves this specific folder without detecting anything. Can be repeated.",
    )
    move_projects.add_argument(
        "--destination", type=Path, default=None,
        help="Destination folder (or the PROJECTS_DESTINATION environment variable).",
    )
    _add_apply_flags(move_projects)
    move_projects.set_defaults(handler=cmd_move_projects)

    undo = subparsers.add_parser(
        "undo",
        help="Undoes an organization: returns the files to their parent folder.",
    )
    _add_shared(undo)
    undo.add_argument("--path", type=Path, default=Path("."), help="Folder to undo.")
    undo.add_argument(
        "--solo-seguras", action="store_true",
        help="Only undoes category folders that are the sole content of their "
             "parent folder, which is the clear signature of an earlier organization.",
    )
    undo.add_argument("--report", type=Path, default=None, help="Saves a Markdown report.")
    _add_apply_flags(undo)
    undo.set_defaults(handler=cmd_undo)

    init_config = subparsers.add_parser(
        "init-config", help="Writes a rules file you can edit."
    )
    init_config.add_argument("--config", type=Path, default=Path("config/rules.json"))
    init_config.add_argument("--force", action="store_true", help="Overwrites it if it exists.")
    init_config.set_defaults(handler=cmd_init_config)

    return parser


def _add_shared(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("--config", type=Path, default=None, help="JSON rules file.")
    sub.add_argument(
        "--exclude", action="append", default=[], metavar="NAME",
        help="Name of a folder that is never touched. Can be repeated.",
    )
    sub.add_argument(
        "--exclude-path", action="append", default=[], metavar="PATH", type=Path,
        help="A specific folder that is never touched, by its path. Can be repeated. "
             "Use it when the name is not enough to tell it apart: excluding 'dia' by "
             "name would also sweep away a course called 'DIA'.",
    )
    sub.add_argument("--verbose", action="store_true", help="Shows the detail of each step.")
    sub.add_argument("--log-file", type=Path, default=None, help="File to save the log to.")


def _add_apply_flags(sub: argparse.ArgumentParser) -> None:
    sub.add_argument(
        "--dry-run", action="store_true", help="Simulates: shows the plan and touches nothing."
    )
    sub.add_argument(
        "--yes", action="store_true", help="Do not ask for confirmation before applying."
    )


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #

def cmd_organize(args: argparse.Namespace, settings: Settings) -> int:
    policy = (
        DuplicatePolicy(args.duplicates) if args.duplicates else settings.duplicate_policy
    )
    ruleset = load_ruleset(
        args.config or settings.config_file, con_comodin=not args.solo_clasificados
    )
    scanner = FileScanner(_scan_filter(args, ruleset))
    planner = OrganizePlanner(
        FileClassifier(ruleset), scanner, duplicate_policy=policy
    )

    plan = planner.plan(args.path, ScanMode(args.mode))
    _emit(reporting.plan_lines(plan))

    if not plan.moves:
        return EXIT_OK
    if not args.dry_run and not _confirm(f"Move {len(plan.moves)} file(s)?", args.yes):
        print("Cancelled. Nothing has been moved.")
        return EXIT_OK

    result = PlanExecutor(dry_run=args.dry_run).execute(plan)
    _emit(reporting.execution_lines(result))

    if args.report:
        reporting.write_markdown_report(args.report, plan, result)
        print(f"Report saved to: {args.report}")

    return EXIT_ERROR if result.errors else EXIT_OK


def cmd_analyze(args: argparse.Namespace, settings: Settings) -> int:
    ruleset = load_ruleset(args.config or settings.config_file)
    scanner = FileScanner(_scan_filter(args, ruleset))
    classifier = FileClassifier(ruleset)

    files = [
        file
        for _, group in scanner.groups(Path(args.path).resolve(), ScanMode(args.mode))
        for file in group
    ]
    _emit(
        reporting.analysis_lines(
            classifier.summarize(files), Path(args.path).resolve(), limit=args.limit
        )
    )
    return EXIT_OK


def cmd_find_projects(args: argparse.Namespace, settings: Settings) -> int:
    detector = ProjectDetector(_scan_filter(args, None))
    candidates: list[ProjectCandidate] = []
    for root in args.path or [Path(".")]:
        candidates.extend(detector.detect(root))
    _emit(reporting.project_lines(candidates))
    return EXIT_OK


def cmd_move_projects(args: argparse.Namespace, settings: Settings) -> int:
    destination = args.destination or settings.projects_destination
    if destination is None:
        print(
            "Missing destination: use --destination or the PROJECTS_DESTINATION variable.",
            file=sys.stderr,
        )
        return EXIT_ERROR

    detector = ProjectDetector(_scan_filter(args, None))
    candidates: list[ProjectCandidate] = []

    for explicit in args.project or []:
        candidate = detector.inspect(explicit)
        if candidate is None:
            # The user asked for it by name: it is respected even without
            # markers, but there is a warning that it does not look like a project.
            if not Path(explicit).is_dir():
                print(f"The folder does not exist: {explicit}", file=sys.stderr)
                return EXIT_ERROR
            print(f"Warning: {explicit} has no project markers; it will be moved anyway.")
            candidate = ProjectCandidate(Path(explicit), markers=(), source_files=0)
        candidates.append(candidate)

    for root in args.path or []:
        candidates.extend(detector.detect(root))

    if not candidates:
        print("No projects found to move.")
        return EXIT_OK

    _emit(reporting.project_lines(candidates))
    print(f"\nDestination: {destination}")

    if not args.dry_run and not _confirm(
        f"Move {len(candidates)} project folder(s)?", args.yes
    ):
        print("Cancelled. Nothing has been moved.")
        return EXIT_OK

    mover = ProjectMover(destination, dry_run=args.dry_run)
    results = mover.move_all(candidates)
    _emit(reporting.project_move_lines(results, dry_run=args.dry_run))
    return EXIT_OK


def cmd_undo(args: argparse.Namespace, settings: Settings) -> int:
    ruleset = load_ruleset(args.config or settings.config_file)
    planner = UndoPlanner(
        ruleset,
        undo_scan_filter(set(args.exclude or []), set(args.exclude_path or [])),
        only_sole_child=args.solo_seguras,
    )

    plan = planner.plan(args.path)
    _emit(reporting.undo_lines(plan))

    if not plan.moves:
        return EXIT_OK
    if not args.dry_run and not _confirm(
        f"Return {len(plan.moves)} file(s) to their parent folder?", args.yes
    ):
        print("Cancelled. Nothing has been moved.")
        return EXIT_OK

    result = PlanExecutor(dry_run=args.dry_run).execute(plan)
    removed = remove_empty_folders(plan, dry_run=args.dry_run)
    _emit(reporting.execution_lines(result))
    print(f"  Category folders emptied: {len(removed)}")

    if args.report:
        reporting.write_markdown_report(args.report, plan, result)
        print(f"Report saved to: {args.report}")

    return EXIT_ERROR if result.errors else EXIT_OK


def cmd_init_config(args: argparse.Namespace, settings: Settings) -> int:
    created = write_default_config(args.config, overwrite=args.force)
    if not created:
        print(f"{args.config} already exists. Use --force to overwrite it.", file=sys.stderr)
        return EXIT_ERROR
    print(f"Configuration created: {args.config}")
    return EXIT_OK


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def _scan_filter(args: argparse.Namespace, ruleset=None) -> ScanFilter:
    """Default exclusions + the category folders + the user's own.

    Excluding the category folders is what makes running the command twice on
    the same folder harmless.
    """
    extra = set(args.exclude or [])
    if ruleset is not None:
        extra |= set(ruleset.folders)
    return ScanFilter.build(
        extra_dirs=extra, excluded_paths=set(getattr(args, "exclude_path", None) or [])
    )


def _confirm(question: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not sys.stdin or not sys.stdin.isatty():
        print(
            "Confirmation is needed to continue, but the input is not interactive. "
            "Run it again with --dry-run to review, or with --yes to apply.",
            file=sys.stderr,
        )
        return False
    answer = input(f"{question} [y/N] ").strip().lower()
    # Spanish answers are still accepted, as in earlier versions.
    return answer in {"y", "yes", "s", "si", "sí"}


def _emit(lines: list[str]) -> None:
    print("\n".join(lines))


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    settings = Settings.from_env()
    args = build_parser().parse_args(argv)
    setup_logging(
        settings.log_level,
        getattr(args, "log_file", None) or settings.log_file,
        verbose=getattr(args, "verbose", False),
    )
    return args.handler(args, settings)


if __name__ == "__main__":
    raise SystemExit(main())
