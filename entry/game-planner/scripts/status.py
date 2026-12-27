#!/usr/bin/env python3
"""Find the GamePlanner project for this session and show its status screen.

    python <skill folder>/scripts/status.py [--root <project>] [--depth N]

The project is the folder that holds .game-planner/. Without --root it is looked for in the
current folder and its parents, then up to --depth levels below the current folder.

The status screen comes from the gp.py next to this file (a copy made by the generator), loaded
in this process. Nothing from the project is run. The project's .game-planner/install.json and
config.json are read, and the hashes of the regular files the record names inside the project.
The work records in docs/game-planner/ and .game-wiki/ are read too, only to count them.
Paths that point outside the project, links (symbolic links, junctions) and files that are not
regular files are not read; the screen lists them. Text from the project is shown with control
characters escaped.

Exit codes:
  0  status shown (problems in the project are reported on screen)
  2  several projects found below the current folder; they are listed, pass --root
  3  no project found
  4  this skill copy is broken (gp.py missing or failing to load), or an unexpected error (a bug)

The last line of the output states the exit code ("Exit code: N"), so whoever reads the output
needs no second command to learn it. argparse exits (--help, a usage error) print no such line.

Standard library only.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import stat
import sys
import unicodedata
from pathlib import Path
from types import ModuleType
from typing import Any

MARKER = ".game-planner"
DEFAULT_DEPTH = 3
MAX_FOLDERS = 20000
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".godot", "Library", "build", "dist", "target"}
HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parent
VERSION_LIMIT = 64
EXIT_LINE = "Exit code: {code}"
_LINK_TAGS = {getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0), getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0)} - {0}


def use_utf8_output() -> None:
    """Write UTF-8 so Korean paths survive Windows code pages such as cp949."""
    if os.environ.get("PYTHONIOENCODING"):
        return
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None and (stream.encoding or "").replace("-", "").lower() != "utf8":
            reconfigure(encoding="utf-8")


def shown(value: Any) -> str:
    """A path or text for one output line, with control characters escaped (as gp.safe_text does).

    Kept here because folders are listed before gp.py is loaded.
    """
    return "".join(
        ascii(char)[1:-1] if unicodedata.category(char) in {"Cc", "Cf", "Cs", "Co", "Zl", "Zp"} else char
        for char in str(value)
    )


def python_command() -> str:
    """The running interpreter's name for printed commands (python, python3, ...)."""
    name = Path(sys.executable or "").name
    return (name[:-4] if name.lower().endswith(".exe") else name) or "python"


def load_gp() -> ModuleType:
    """Load the gp.py copy next to this file without writing bytecode into the skill folder."""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("game_planner_entry_gp", HERE / "gp.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {HERE / 'gp.py'}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def is_project(folder: Path) -> bool:
    """True when folder holds .game-planner/. A linked .game-planner counts (the screen reports it) but is not followed."""
    try:
        info = os.lstat(folder / MARKER)
    except OSError:
        return False
    return stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) in _LINK_TAGS


def _is_link(entry: os.DirEntry) -> bool:
    """Symbolic links and Windows junctions are not followed (the same test as gp.is_link).

    Other reparse points, such as cloud sync placeholders, are ordinary folders.
    """
    if entry.is_symlink():
        return True
    try:
        info = os.lstat(entry.path)
    except OSError:
        return True
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) in _LINK_TAGS


def find_below(start: Path, depth: int) -> tuple[list[Path], bool]:
    """Projects up to `depth` levels below start (not inside one already found), sorted by path.

    Skips tool and build folders and folders whose name starts with a dot, does not follow links,
    and stops after MAX_FOLDERS folders. Returns (projects, whether the search stopped early).
    """
    found: list[Path] = []
    level, seen = [start], 0
    for _ in range(depth):
        next_level: list[Path] = []
        for folder in level:
            try:
                with os.scandir(folder) as entries:
                    children = sorted((e for e in entries if e.is_dir(follow_symlinks=False)), key=lambda e: e.name)
            except OSError:
                continue
            for entry in children:
                if entry.name.startswith(".") or entry.name in SKIP_DIRS or _is_link(entry):
                    continue
                seen += 1
                if seen > MAX_FOLDERS:
                    return sorted(found, key=lambda p: str(p).lower()), True
                (found if is_project(Path(entry.path)) else next_level).append(Path(entry.path))
        level = next_level
    return sorted(found, key=lambda p: str(p).lower()), False


def read_json(gp: ModuleType, root: Path, relative: str) -> Any:
    """A JSON file below root through gp's checked reader (no links, size limit); None when unusable."""
    data, problem = gp.read_inside(root, relative, gp.JSON_LIMIT)
    if data is None or problem:
        return None
    return gp.parse_json(data)[0]


def version_tuple(value: Any) -> tuple[int, ...] | None:
    """(0, 3, 0) for "0.3.0". None for anything that is not a short version text."""
    if not isinstance(value, str) or len(value) > VERSION_LIMIT:
        return None
    parts = re.findall(r"\d+", value.split("+", 1)[0].split("-", 1)[0])
    if not parts or any(len(part) > 9 for part in parts):
        return None
    return tuple(int(part) for part in parts)


def is_local_absolute(path: str) -> bool:
    """True for "C:\\..." or "C:/..." on Windows, and for "/..." (not "//...") elsewhere."""
    if os.name == "nt":
        return re.match(r"[A-Za-z]:[\\/]", path) is not None
    return path.startswith("/") and not path.startswith("//")


def source_repo(gp: ModuleType) -> str:
    """The GamePlanner repository named in this skill copy's install.json, when it is a local folder."""
    record = read_json(gp, SKILL_DIR, "install.json")
    repo = record.get("source_repo") if isinstance(record, dict) else None
    # A copy inside a received project may name any path. Only plain local absolute paths are
    # checked on disk: a drive path (C:\...) on Windows, a path starting with a single / elsewhere.
    # Network paths (\\server, //server, /\server) and device paths (\\?\, \??\) are never touched.
    if not isinstance(repo, str) or gp.safe_text(repo, 1000) != repo or not is_local_absolute(repo):
        return "<GamePlanner repository>"
    try:
        if Path(repo, "scripts", "install_user.py").is_file():
            return repo
    except (OSError, ValueError):
        pass
    return "<GamePlanner repository>"


def version_advice(root: Path, gp: ModuleType) -> list[str]:
    project_raw = None
    for relative in (f"{MARKER}/install.json", f"{MARKER}/config.json"):
        data = read_json(gp, root, relative)
        if isinstance(data, dict) and data.get("game_planner_version"):
            project_raw = data["game_planner_version"]
            break
    version_data, _ = gp.read_inside(SKILL_DIR, "VERSION", 1024)
    skill_raw = version_data.decode("utf-8", "replace").strip() if version_data is not None else None
    project, skill = version_tuple(project_raw), version_tuple(skill_raw)
    if project is None or skill is None:
        return []
    width = max(len(project), len(skill))
    project, skill = project + (0,) * (width - len(project)), skill + (0,) * (width - len(skill))
    repo = source_repo(gp)
    python = python_command()
    if project < skill:
        return [f"Upgrade suggested: the project's GamePlanner files are {shown(project_raw)}, "
                f"this skill is {shown(skill_raw)}. "
                f"Run: {python} {shown(Path(repo, 'scripts', 'bootstrap_project.py'))} \"{shown(root)}\" --upgrade"]
    if skill < project:
        return [f"This skill ({shown(skill_raw)}) is older than the project's GamePlanner files ({shown(project_raw)}). "
                f"Update it: {python} {shown(Path(repo, 'scripts', 'install_user.py'))} --update"]
    return []


def show_screen(argv: list[str] | None = None) -> int:
    """Print the status screen (or why there is none) and return the exit code."""
    use_utf8_output()
    parser = argparse.ArgumentParser(description="Find the GamePlanner project and show its status screen.")
    parser.add_argument("--root", type=Path, default=None, help="project folder (the one that holds .game-planner/)")
    parser.add_argument("--depth", type=int, default=DEFAULT_DEPTH,
                        help=f"folder levels below the current folder to search (default {DEFAULT_DEPTH})")
    args = parser.parse_args(argv)
    if args.depth < 0:
        parser.error("--depth must be 0 or more")
    cwd = Path.cwd().resolve()

    if args.root is not None:
        root: Path | None = args.root.expanduser().resolve()
        if not is_project(root):
            print(f"No GamePlanner project at {shown(root)} (no {MARKER}/ folder).")
            print("Next: pass the folder that holds .game-planner/, or install GamePlanner there first.")
            return 3
    else:
        root = next((folder for folder in (cwd, *cwd.parents) if is_project(folder)), None)
        if root is None:
            projects, stopped = find_below(cwd, args.depth)
            if stopped:
                print(f"Search stopped after {MAX_FOLDERS} folders; results may be incomplete.")
            if len(projects) > 1:
                print(f"Several GamePlanner projects below {shown(cwd)}:")
                for project in projects:
                    print(f"- {shown(project)}")
                print("Ask which one is meant, then run again with --root <project>.")
                return 2
            if not projects:
                print(f"No GamePlanner project (.game-planner/) at or above {shown(cwd)}, "
                      f"or up to {args.depth} levels below it.")
                print("Next: for a new game, install GamePlanner into the game folder first "
                      "(see the install section of this skill); for an existing one, run again with --root <project>.")
                return 3
            root = projects[0]

    print(f"GamePlanner project: {shown(root)}")
    update = f"{python_command()} <GamePlanner repository>/scripts/install_user.py --update"
    try:
        gp = load_gp()
    except Exception as exc:  # a broken skill copy must not look like a project problem
        print(f"Cannot show the status: {shown(HERE / 'gp.py')} failed to load "
              f"({type(exc).__name__}: {shown(exc)[:300]}). Update this skill: {update}")
        return 4
    try:
        gp.show_status(root)
        advice = version_advice(root, gp)
    except Exception as exc:  # project data is checked before use, so this is a bug
        print(f"Cannot show the status: unexpected error ({type(exc).__name__}: {shown(exc)[:300]}). "
              f"The project's {MARKER}/*.json files may be damaged; look at them, "
              f"or update this skill in case the error is fixed: {update}")
        return 4
    for line in advice:
        print(line)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Show the screen, then state the exit code on the last line of the output.

    An agent tool that runs one command at a time and reads its output learns the result without
    chaining a second command after this one. argparse exits pass through without the line.
    """
    code = show_screen(argv)
    print(EXIT_LINE.format(code=code))
    return code


if __name__ == "__main__":
    sys.exit(main())
