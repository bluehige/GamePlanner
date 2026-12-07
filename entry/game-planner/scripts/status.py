#!/usr/bin/env python3
"""Find the GamePlanner project for this session and show its status screen.

    python <skill folder>/scripts/status.py [--root <project>] [--depth N]

The project is the folder that holds .game-planner/. Without --root it is looked for in the
current folder and its parents, then up to --depth levels below the current folder.

The status screen comes from the gp.py next to this file (a copy made by the generator), loaded
in this process. Nothing from the project is run: only its JSON files and file hashes are read.

Exit codes:
  0  status shown (problems in the project are reported on screen)
  2  several projects found below the current folder; they are listed, pass --root
  3  no project found
  4  the status could not be read because this skill copy is broken (gp.py missing or failing)

Standard library only.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import stat
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

MARKER = ".game-planner"
DEFAULT_DEPTH = 3
MAX_FOLDERS = 20000
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".godot", "Library", "build", "dist", "target"}
HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parent


def use_utf8_output() -> None:
    """Write UTF-8 so Korean paths survive Windows code pages such as cp949."""
    if os.environ.get("PYTHONIOENCODING"):
        return
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None and (stream.encoding or "").replace("-", "").lower() != "utf8":
            reconfigure(encoding="utf-8")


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
    return (folder / MARKER).is_dir()


def _is_link(entry: os.DirEntry) -> bool:
    """Symbolic links and Windows junctions are not followed."""
    if entry.is_symlink():
        return True
    try:
        attributes = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
    except OSError:
        return True
    return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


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


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def version_tuple(value: Any) -> tuple[int, ...] | None:
    parts = re.findall(r"\d+", value.split("+", 1)[0].split("-", 1)[0]) if isinstance(value, str) else []
    return tuple(int(part) for part in parts) if parts else None


def version_advice(root: Path) -> list[str]:
    project_raw = next((data["game_planner_version"] for rel in ("install.json", "config.json")
                        for data in [read_json(root / MARKER / rel)]
                        if isinstance(data, dict) and data.get("game_planner_version")), None)
    try:
        skill_raw = (SKILL_DIR / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        skill_raw = None
    project, skill = version_tuple(project_raw), version_tuple(skill_raw)
    if project is None or skill is None:
        return []
    width = max(len(project), len(skill))
    project, skill = project + (0,) * (width - len(project)), skill + (0,) * (width - len(skill))
    record = read_json(SKILL_DIR / "install.json")
    repo = record.get("source_repo") if isinstance(record, dict) else None
    if not (isinstance(repo, str) and Path(repo, "scripts", "install_user.py").is_file()):
        repo = "<GamePlanner repository>"
    if project < skill:
        return [f"Upgrade suggested: the project's GamePlanner files are {project_raw}, this skill is {skill_raw}. "
                f"Run: python {Path(repo, 'scripts', 'bootstrap_project.py')} \"{root}\" --upgrade"]
    if skill < project:
        return [f"This skill ({skill_raw}) is older than the project's GamePlanner files ({project_raw}). "
                f"Update it: python {Path(repo, 'scripts', 'install_user.py')} --update"]
    return []


def main(argv: list[str] | None = None) -> int:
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
            print(f"No GamePlanner project at {root} (no {MARKER}/ folder).")
            print("Next: pass the folder that holds .game-planner/, or install GamePlanner there first.")
            return 3
    else:
        root = next((folder for folder in (cwd, *cwd.parents) if is_project(folder)), None)
        if root is None:
            projects, stopped = find_below(cwd, args.depth)
            if stopped:
                print(f"Search stopped after {MAX_FOLDERS} folders; results may be incomplete.")
            if len(projects) > 1:
                print(f"Several GamePlanner projects below {cwd}:")
                for project in projects:
                    print(f"- {project}")
                print("Ask which one is meant, then run again with --root <project>.")
                return 2
            if not projects:
                print(f"No GamePlanner project (.game-planner/) at or above {cwd}, "
                      f"or up to {args.depth} levels below it.")
                print("Next: for a new game, install GamePlanner into the game folder first "
                      "(see the install section of this skill); for an existing one, run again with --root <project>.")
                return 3
            root = projects[0]

    print(f"GamePlanner project: {root}")
    try:
        load_gp().show_status(root)
    except Exception as exc:  # a broken skill copy must not look like a project problem
        print(f"Cannot show the status: {HERE / 'gp.py'} failed ({type(exc).__name__}: {exc}). "
              "Update this skill: python <GamePlanner repository>/scripts/install_user.py --update")
        return 4
    for line in version_advice(root):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
