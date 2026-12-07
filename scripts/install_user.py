#!/usr/bin/env python3
"""Install or update the GamePlanner entry skill (entry/game-planner/) in the tools' skill folders.

    python scripts/install_user.py --agents codex,claude      # user-scope skill folders of these tools
    python scripts/install_user.py --project <game folder>    # project-scope skill folders instead
    python scripts/install_user.py --update                   # update every copy installed before
    python scripts/install_user.py --status                   # show installed copies; write nothing

Skill folders come from adapters/tools.json (facts skills_user and skills_project). Tools that share
a folder get one copy. Every copy gets install.json with the source version, commit and file hashes,
so a later run can tell files edited by hand (left alone unless --force) from files it may replace.

A copy's install.json is data that may come from someone else (a project-scope copy travels with
the game repository). Its paths must be plain relative paths inside the copy; nothing outside the
copy is read or removed because of it, and nothing is written through a link (symbolic link or
junction) at or below the copy (below the project with --project).

Exit codes: 0 success; 1 a copy was refused or failed, there was no installed copy to update, or the
generated entry files are out of date; 2 bad arguments or bad tool data.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from . import generate
    from .bootstrap_project import source_info
    from .gp import (
        FILE_LIMIT,
        HASH_METHOD,
        JSON_LIMIT,
        content_hash,
        first_link,
        is_link,
        parse_json,
        python_command,
        read_inside,
        record_path_problem,
        resolve_inside,
        safe_text,
        use_utf8_output,
    )
    from .tool_adapters import fact_data, load_tool_data, parse_agents, tool_ids
except ImportError:
    sys.dont_write_bytecode = True
    _HERE = str(Path(__file__).resolve().parent)
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    import generate  # type: ignore[no-redef]
    from bootstrap_project import source_info  # type: ignore[no-redef]
    from gp import (  # type: ignore[no-redef]
        FILE_LIMIT,
        HASH_METHOD,
        JSON_LIMIT,
        content_hash,
        first_link,
        is_link,
        parse_json,
        python_command,
        read_inside,
        record_path_problem,
        resolve_inside,
        safe_text,
        use_utf8_output,
    )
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
        # Folders inside a project are not resolved: a link there may point anywhere, even to a network path.
        where = os.path.abspath(folder) if project is not None else str(folder.resolve())
        key = where.lower() if sys.platform == "win32" else where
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


def read_record(copy: Path) -> tuple[dict[str, Any] | None, str | None, bool]:
    """Return (record, problem, names this skill).

    The record is usable only when it names this skill and every entry of its file list is a plain
    relative path inside the copy with a hash text. A record that names this skill but has other
    entries is refused (the third value is still True), so --update reports it instead of skipping it.
    """
    path_text = safe_text(str(copy / RECORD_FILE), 1000)
    data, problem = read_inside(copy, RECORD_FILE, JSON_LIMIT)
    if data is None and problem is None:
        return None, f"{safe_text(str(copy), 1000)} exists but has no {RECORD_FILE}; it was not installed by install_user.py", False
    if problem is None:
        data, problem = parse_json(data)
    if problem:
        return None, f"cannot read {path_text}: {problem}", False
    if not isinstance(data, dict) or data.get("skill") != SKILL_NAME or not isinstance(data.get("files"), dict):
        return None, f"{path_text} is not a GamePlanner entry skill record", False
    bad = []
    for rel, value in data["files"].items():
        reason = record_path_problem(rel) or (None if isinstance(value, str) else "the recorded hash is not text")
        if reason:
            bad.append(f"{safe_text(rel)} ({reason})")
    if bad:
        listed = "; ".join(bad[:5]) + (f"; and {len(bad) - 5} more" if len(bad) > 5 else "")
        return None, (
            f"{path_text} was not written by install_user.py: its file list has entries that are not plain "
            f"paths inside the copy: {listed}. --force installs over the copy and never reads or removes those entries"
        ), True
    return data, None, True


def hash_inside(copy: Path, rel: str) -> tuple[str | None, str | None]:
    """(hash, None), (None, None) when missing, or (None, why the file cannot be used)."""
    data, problem = read_inside(copy, rel, FILE_LIMIT)
    return (None if data is None else content_hash(data)), problem


def link_problem(copy: Path, project: Path | None, relatives: list[str]) -> str | None:
    """Why the copy cannot be used without going through a link, or None.

    Checked: the folders from the project down to the copy (with --project) or the copy folder
    itself (user scope; the folders above it are the user's choice), and every path below the copy.
    """
    linked: list[str] = []
    errors: list[str] = []
    if project is not None:
        try:
            inner = copy.relative_to(project).as_posix()
        except ValueError:
            inner = ""
        link, error = first_link(project, inner) if inner else (None, None)
        if link is not None:
            linked.append(str(project.joinpath(*link.split("/"))))
        if error:
            errors.append(error)
    elif is_link(copy):
        linked.append(str(copy))
    if not linked and os.path.isdir(copy):
        for rel in relatives:
            link, error = first_link(copy, rel)
            if link is not None and str(copy.joinpath(*link.split("/"))) not in linked:
                linked.append(str(copy.joinpath(*link.split("/"))))
            if error:
                errors.append(error)
    if linked:
        return (
            f"{', '.join(safe_text(item, 1000) for item in linked)} is a link (symbolic link or junction). "
            "Nothing was changed; install_user.py does not write through links, even with --force. "
            "Replace the link with a plain folder or file, or install somewhere else."
        )
    if errors:
        return f"{safe_text(errors[0], 1000)}. Nothing was changed."
    return None


def is_kept_file(copy: Path, rel: str, kept: list[str]) -> bool:
    """True when rel below the copy is the same file as one of the kept (source) files.

    On a file system that ignores case, or through a short 8.3 name or a hard link, a record entry
    such as "skill.md" can name SKILL.md itself; removing it would remove a source file. The test is
    file identity (device and inode); where the file system reports no inode, names are compared
    ignoring case. A path that cannot be checked counts as kept, so it is never removed.
    """
    target, problem = resolve_inside(copy, rel)
    if target is None:
        return True
    try:
        info = os.lstat(target)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    if not info.st_ino:
        return rel.casefold() in {name.casefold() for name in kept}
    for name in kept:
        if name == rel:
            continue
        try:
            if os.path.samestat(info, os.lstat(copy.joinpath(*name.split("/")))):
                return True
        except OSError:
            continue
    return False


def make_plan(copy: Path, files: dict[str, bytes], force: bool, project: Path | None = None) -> Plan:
    plan = Plan()
    plan.refused = link_problem(copy, project, [*files, RECORD_FILE])
    if plan.refused:
        return plan
    if os.path.lexists(copy) and not copy.is_dir():
        plan.refused = f"{safe_text(str(copy), 1000)} exists and is not a folder"
        return plan
    if not os.path.lexists(copy):
        plan.fresh = True
        plan.write = sorted(files)
        return plan
    record, problem, _ = read_record(copy)
    recorded: dict[str, str] = (record or {}).get("files") or {}
    if record is None and not force:
        plan.refused = f"{problem}. Nothing was changed; use --force to install over it."
        return plan
    plan.refused = link_problem(copy, None, sorted(recorded))
    if plan.refused:
        return plan
    for rel, data in sorted(files.items()):
        actual, problem = hash_inside(copy, rel)
        if problem:
            plan.refused = f"cannot use {safe_text(rel)} in the copy: {problem}. Nothing was changed."
            return plan
        wanted = content_hash(data)
        if actual == wanted:
            continue
        if actual is not None and actual != recorded.get(rel):
            plan.edited.append(rel)
        plan.write.append(rel)
    for rel, expected in sorted(recorded.items()):
        if rel in files or is_kept_file(copy, rel, [*files, RECORD_FILE]):
            continue  # a source file, possibly under another spelling of its name: never removed
        actual, problem = hash_inside(copy, rel)
        if actual is None:
            continue  # missing, or not a regular file: never removed
        if actual == expected:
            plan.remove.append(rel)
        else:
            plan.edited.append(rel)
            plan.keep_removed.append(rel)
    if plan.edited and not force and record is not None:
        plan.refused = (
            f"{safe_text(str(copy), 1000)} has files edited by hand: "
            f"{safe_text(', '.join(sorted(plan.edited)), 2000)}. Nothing was changed; use --force to overwrite them."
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
    """Write the plan. Return True when anything on disk changed.

    plan.remove is cut down to the files actually removed.
    """
    old_record = read_record(copy)[0] if copy.is_dir() else None
    changed = False
    for rel in plan.write:
        target = copy.joinpath(*rel.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(files[rel])
        changed = True
    candidates, plan.remove = plan.remove, []
    for rel in candidates:
        # Checked again right before removing: a regular file below the copy, reached without links.
        # After the writes, so a source file just written under another spelling is recognised too.
        target, problem = resolve_inside(copy, rel)
        if target is None or is_kept_file(copy, rel, [*files, RECORD_FILE]):
            continue
        try:
            if not stat.S_ISREG(os.lstat(target).st_mode):
                continue
        except OSError:
            continue
        target.unlink()
        plan.remove.append(rel)
        changed = True
        parts = rel.split("/")
        for depth in range(len(parts) - 1, 0, -1):  # empty folders inside the copy only
            try:
                copy.joinpath(*parts[:depth]).rmdir()
            except OSError:
                break
    if changed or not same_record(old_record, record):
        with open(copy / RECORD_FILE, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
        changed = True
    return changed


def installed_version(copy: Path, project: Path | None = None) -> tuple[str, str | None]:
    """(text to show, version) of a copy; version is None when there is no usable record."""
    problem = link_problem(copy, project, [])
    if problem is not None:
        if "is a link" in problem:
            return "a link (symbolic link or junction) on the way; not read", None
        return f"not read: {problem.removesuffix(' Nothing was changed.').rstrip('.')}", None
    if not os.path.lexists(copy):
        return "not installed", None
    record, _, ours = read_record(copy)
    if record is None:
        return ("present, install record not usable" if ours else "present, no install record"), None
    version = safe_text(record.get("game_planner_version") or "unknown version")
    return version, version


def show_copies(data: dict[str, Any], home: Path, project: Path | None, source_version: str) -> bool:
    """Print every copy in the user-scope folders (and project-scope ones with --project).

    Return True when installed copies disagree on the version.
    """
    groups = [("User-scope copies", destinations(data, tool_ids(data), home, None), None)]
    if project is not None:
        groups.append(("Project-scope copies", destinations(data, tool_ids(data), home, project), project))
    versions: set[str] = set()
    for title, found, base in groups:
        print(f"{title} (source version {source_version}):")
        for destination in found:
            text, version = installed_version(destination.copy, base)
            if version is not None:
                versions.add(version)
            print(f"- {safe_text(str(destination.copy), 1000)} ({', '.join(destination.tools)}): {text}")
    if len(versions) > 1:
        print(f"Warning: installed copies have different versions ({', '.join(sorted(versions))}). "
              f"Run: {python_command()} scripts/install_user.py --update"
              + (f" --project \"{safe_text(str(project), 1000)}\"" if project is not None else ""))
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
            # A linked copy, or a record that names this skill but cannot be used, is refused below.
            linked = link_problem(destination.copy, project, [RECORD_FILE]) is not None
            if not linked and not os.path.lexists(destination.copy):
                continue
            if not linked and not read_record(destination.copy)[2]:
                print(f"Skipping {safe_text(str(destination.copy), 1000)} ({', '.join(destination.tools)}): "
                      f"no {RECORD_FILE} from install_user.py")
                continue
            installed.append(destination)
        if not installed:
            print(f"No installed copies to update. Install first: {python_command()} scripts/install_user.py "
                  "--agents <tools>")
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
        print(f"Run: {python_command()} scripts/generate.py all")
        return 1

    files = source_files(repo_root)
    record = new_record(files, source_version, source_info(repo_root), repo_root)
    failed = False
    prefix = "[dry run] " if args.dry_run else ""
    for destination in targets:
        copy = destination.copy
        label = f"{safe_text(str(copy), 1000)} ({', '.join(destination.tools)})"
        plan = make_plan(copy, files, args.force, project)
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
            print(f"FAILED {label}: {safe_text(str(error), 1000)}")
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
