#!/usr/bin/env python3
"""Install or update the GamePlanner entry skill (entry/game-planner/) in the tools' skill folders.

    python scripts/install_user.py --agents codex,claude      # user-scope skill folders of these tools
    python scripts/install_user.py --project <game folder>    # project-scope skill folders instead
    python scripts/install_user.py --update                   # update every copy installed before
    python scripts/install_user.py --status                   # show installed copies; write nothing

Skill folders come from adapters/tools.json (facts skills_user and skills_project). Tools that share
a folder get one copy. Every copy gets install.json with the source version, commit and file hashes,
so a later run can tell files edited by hand (left alone unless --force) from files it may replace.

Exit codes: 0 success, 1 a copy was refused or failed, 2 bad arguments or bad tool data.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from . import generate
    from .bootstrap_project import source_info
    from .gp import HASH_METHOD, content_hash, use_utf8_output
    from .tool_adapters import fact_data, load_tool_data, parse_agents, tool_ids
except ImportError:
    sys.dont_write_bytecode = True
    _HERE = str(Path(__file__).resolve().parent)
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    import generate  # type: ignore[no-redef]
    from bootstrap_project import source_info  # type: ignore[no-redef]
    from gp import HASH_METHOD, content_hash, use_utf8_output  # type: ignore[no-redef]
    from tool_adapters import fact_data, load_tool_data, parse_agents, tool_ids  # type: ignore[no-redef]

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_NAME = "game-planner"
RECORD_FILE = "install.json"
RECORD_VERSION = 1
SKIPPED_PARTS = {"__pycache__"}


@dataclass
class Destination:
    folder: Path              # the tool's skill folder; the copy is folder / SKILL_NAME
    tools: list[str]

    @property
    def copy(self) -> Path:
        return self.folder / SKILL_NAME


@dataclass
class Plan:
    write: list[str] = field(default_factory=list)       # new or changed files
    remove: list[str] = field(default_factory=list)      # files the source no longer has, untouched since install
    keep_removed: list[str] = field(default_factory=list)  # files the source no longer has, edited by hand
    edited: list[str] = field(default_factory=list)      # files that differ from the record (or foreign files in our paths)
    refused: str | None = None
    fresh: bool = False


def expand(value: str, home: Path) -> Path:
    if value == "~":
        return home
    if value.startswith("~/"):
        return home / value[2:]
    return Path(value)


def skill_folder(data: dict[str, Any], tool: str, home: Path, project: Path | None) -> Path:
    fact = "skills_project" if project is not None else "skills_user"
    value = fact_data(data, tool, fact)
    if not isinstance(value, str) or not value:
        raise ValueError(f"adapters/tools.json has no {fact} folder for {tool}")
    if project is not None:
        return project / value
    return expand(value, home)


def destinations(data: dict[str, Any], tools: list[str], home: Path, project: Path | None) -> list[Destination]:
    found: dict[str, Destination] = {}
    for tool in tools:
        folder = skill_folder(data, tool, home, project)
        key = str(folder.resolve()).lower() if sys.platform == "win32" else str(folder.resolve())
        if key in found:
            found[key].tools.append(tool)
        else:
            found[key] = Destination(folder, [tool])
    return list(found.values())


def source_files(repo_root: Path) -> dict[str, bytes]:
    """Every file of the entry skill folder: {POSIX path inside the folder: bytes}."""
    base = repo_root / generate.ENTRY_DIR
    files: dict[str, bytes] = {}
    for path in sorted(base.rglob("*")):
        rel = path.relative_to(base).as_posix()
        if not path.is_file() or rel == RECORD_FILE or SKIPPED_PARTS.intersection(path.relative_to(base).parts):
            continue
        files[rel] = path.read_bytes()
    return files


def read_record(copy: Path) -> tuple[dict[str, Any] | None, str | None]:
    """Return (record, problem). The record is ours only when it names this skill and lists file hashes."""
    path = copy / RECORD_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, f"{copy} exists but has no {RECORD_FILE}; it was not installed by install_user.py"
    except (OSError, ValueError) as exc:
        return None, f"cannot read {path}: {exc}"
    if not isinstance(data, dict) or data.get("skill") != SKILL_NAME or not isinstance(data.get("files"), dict):
        return None, f"{path} is not a GamePlanner entry skill record"
    return data, None


def file_hash(path: Path) -> str | None:
    try:
        return content_hash(path.read_bytes())
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
        return None
    except PermissionError:
        if path.is_dir():
            return None
        raise


def make_plan(copy: Path, files: dict[str, bytes], force: bool) -> Plan:
    plan = Plan()
    if copy.exists() and not copy.is_dir():
        plan.refused = f"{copy} exists and is not a folder"
        return plan
    if not copy.exists():
        plan.fresh = True
        plan.write = sorted(files)
        return plan
    record, problem = read_record(copy)
    recorded: dict[str, str] = (record or {}).get("files") or {}
    if record is None and not force:
        plan.refused = f"{problem}. Nothing was changed; use --force to install over it."
        return plan
    for rel, data in sorted(files.items()):
        actual = file_hash(copy / rel)
        wanted = content_hash(data)
        if actual == wanted:
            continue
        if actual is not None and actual != recorded.get(rel):
            plan.edited.append(rel)
        plan.write.append(rel)
    for rel, expected in sorted(recorded.items()):
        if rel in files:
            continue
        actual = file_hash(copy / rel)
        if actual is None:
            continue
        if actual == expected:
            plan.remove.append(rel)
        else:
            plan.edited.append(rel)
            plan.keep_removed.append(rel)
    if plan.edited and not force and record is not None:
        plan.refused = (
            f"{copy} has files edited by hand: {', '.join(sorted(plan.edited))}. "
            "Nothing was changed; use --force to overwrite them."
        )
    return plan


def new_record(files: dict[str, bytes], version: str, source: dict[str, Any], repo_root: Path) -> dict[str, Any]:
    return {
        "record_version": RECORD_VERSION,
        "skill": SKILL_NAME,
        "game_planner_version": version,
        "source": source,
        "source_repo": str(repo_root.resolve()),
        "installed_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "installed_by": "scripts/install_user.py",
        "hash_method": HASH_METHOD,
        "files": {rel: content_hash(data) for rel, data in sorted(files.items())},
    }


def same_record(old: dict[str, Any] | None, new: dict[str, Any]) -> bool:
    if old is None:
        return False
    keys = [key for key in new if key != "installed_at"]
    return all(old.get(key) == new[key] for key in keys)


def apply(copy: Path, plan: Plan, files: dict[str, bytes], record: dict[str, Any]) -> bool:
    """Write the plan. Return True when anything on disk changed."""
    old_record, _ = read_record(copy) if copy.is_dir() else (None, None)
    changed = False
    for rel in plan.write:
        target = copy / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(files[rel])
        changed = True
    for rel in plan.remove:
        target = copy / rel
        target.unlink()
        changed = True
        parent = target.parent
        while parent != copy:
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent
    if changed or not same_record(old_record, record):
        with open(copy / RECORD_FILE, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
        changed = True
    return changed


def installed_version(copy: Path) -> str:
    if not copy.exists():
        return "not installed"
    record, _ = read_record(copy)
    if record is None:
        return "present, no install record"
    return str(record.get("game_planner_version") or "unknown version")


def show_copies(data: dict[str, Any], home: Path, project: Path | None, source_version: str) -> bool:
    """Print every copy in the user-scope folders (and project-scope ones with --project).

    Return True when installed copies disagree on the version.
    """
    groups = [("User-scope copies", destinations(data, tool_ids(data), home, None))]
    if project is not None:
        groups.append(("Project-scope copies", destinations(data, tool_ids(data), home, project)))
    versions: set[str] = set()
    for title, found in groups:
        print(f"{title} (source version {source_version}):")
        for destination in found:
            version = installed_version(destination.copy)
            if destination.copy.is_dir() and version not in ("present, no install record",):
                versions.add(version)
            print(f"- {destination.copy} ({', '.join(destination.tools)}): {version}")
    if len(versions) > 1:
        print(f"Warning: installed copies have different versions ({', '.join(sorted(versions))}). "
              "Run: python scripts/install_user.py --update"
              + (f" --project \"{project}\"" if project is not None else ""))
        return True
    return False


def main(argv: list[str] | None = None) -> int:
    use_utf8_output()
    parser = argparse.ArgumentParser(description="Install or update the GamePlanner entry skill for your tools.")
    parser.add_argument("--agents", default=None,
                        help="comma-separated tool ids, as for bootstrap_project.py --agents (default: codex)")
    parser.add_argument("--home", type=Path, default=None, help="home folder used for ~ (default: your home)")
    parser.add_argument("--project", type=Path, default=None,
                        help="install into this project's project-scope skill folders instead of the user scope")
    parser.add_argument("--force", action="store_true",
                        help="overwrite files edited by hand and folders without an install record")
    parser.add_argument("--dry-run", action="store_true", help="show what would change without writing anything")
    parser.add_argument("--status", action="store_true", help="only show the installed copies and their versions")
    parser.add_argument("--update", action="store_true",
                        help="update every copy this script installed (all tools' folders); installs nothing new; "
                        "do not combine with --agents")
    parser.add_argument("--repo", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.update and args.agents is not None:
        print("error: --update finds the installed copies itself; do not combine it with --agents", file=sys.stderr)
        return 2

    repo_root = args.repo.resolve()
    home = (args.home if args.home is not None else Path.home()).expanduser().resolve()
    project = args.project.expanduser().resolve() if args.project is not None else None
    try:
        data = load_tool_data(repo_root)
        tools = tool_ids(data) if args.update else parse_agents(args.agents, data)
        source_version = generate.plugin_version(repo_root)
        targets = destinations(data, tools, home, project)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if project is not None and not project.is_dir():
        print(f"error: project folder does not exist: {project}", file=sys.stderr)
        return 2

    if args.status:
        show_copies(data, home, project, source_version)
        return 0

    if args.update:
        installed: list[Destination] = []
        for destination in targets:
            if not destination.copy.exists():
                continue
            if read_record(destination.copy)[0] is None:
                print(f"Skipping {destination.copy} ({', '.join(destination.tools)}): "
                      f"no {RECORD_FILE} from install_user.py")
                continue
            installed.append(destination)
        if not installed:
            print("No installed copies to update. Install first: python scripts/install_user.py --agents <tools>")
            return 1
        targets = installed

    try:
        problems = generate.check(["entry"], repo_root)
    except ValueError as error:
        problems = [str(error)]
    if problems:
        print("The entry skill files are out of date; nothing was installed:")
        for problem in problems:
            print(f"- {problem}")
        print("Run: python scripts/generate.py all")
        return 1

    files = source_files(repo_root)
    record = new_record(files, source_version, source_info(repo_root), repo_root)
    failed = False
    prefix = "[dry run] " if args.dry_run else ""
    for destination in targets:
        copy = destination.copy
        label = f"{copy} ({', '.join(destination.tools)})"
        plan = make_plan(copy, files, args.force)
        if plan.refused:
            print(f"{prefix}REFUSED {label}: {plan.refused}")
            failed = True
            continue
        if args.dry_run:
            if plan.fresh:
                print(f"{prefix}{label}: would install {len(plan.write)} files")
            elif not plan.write and not plan.remove:
                print(f"{prefix}{label}: up to date")
            else:
                print(f"{prefix}{label}: would update")
            for rel in [] if plan.fresh else plan.write:
                print(f"  {'overwrite edited' if rel in plan.edited else 'write'} {rel}")
            for rel in plan.remove:
                print(f"  remove {rel}")
            for rel in plan.keep_removed:
                print(f"  keep {rel} (no longer in the source, edited by hand)")
            continue
        try:
            changed = apply(copy, plan, files, record)
        except OSError as error:
            print(f"FAILED {label}: {error}")
            failed = True
            continue
        if plan.fresh:
            print(f"{label}: installed {len(plan.write)} files, version {source_version}")
        elif not changed:
            print(f"{label}: up to date ({source_version})")
        else:
            print(f"{label}: updated to {source_version} "
                  f"({len(plan.write)} written, {len(plan.remove)} removed)")
            for rel in plan.write:
                print(f"  {'overwrote edited' if rel in plan.edited else 'wrote'} {rel}")
            for rel in plan.remove:
                print(f"  removed {rel}")
            for rel in plan.keep_removed:
                print(f"  kept {rel} (no longer in the source, edited by hand)")

    print()
    show_copies(data, home, project, source_version)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
