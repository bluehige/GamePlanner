#!/usr/bin/env python3
"""Bootstrap GamePlanner contracts, project skill, tools, and LLM Wiki in a game repository.

The target may be a repository received from someone else. Its files, links and install record are
data: a run reads and writes only below the target, never through a link (symbolic link or junction),
and stops before writing anything when a path it would read, merge, write or back up is a link or an
existing file it must merge is not UTF-8 text. Exit codes: 0 done, 2 bad arguments or the run was
refused (the message starts with "GamePlanner bootstrap FAILED" or "GamePlanner upgrade FAILED").
"""

from __future__ import annotations

import argparse
import difflib
import fnmatch
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

try:
    from .gp import (
        AGENTS_BLOCK_END,
        AGENTS_BLOCK_START,
        CONFIG_FILE,
        FILE_LIMIT,
        HASH_METHOD,
        INSTALL_RECORD,
        INSTALL_RECORD_VERSION,
        clean_install_record,
        content_hash,
        extract_block,
        file_hash,
        first_link,
        read_config,
        read_inside,
        read_install_record,
        safe_text,
        use_utf8_output,
    )
    from .tool_adapters import guidance_block, load_tool_data, parse_agents, tool_ids
except ImportError:
    sys.dont_write_bytecode = True
    _HERE = str(Path(__file__).resolve().parent)
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    from gp import (  # type: ignore[no-redef]
        AGENTS_BLOCK_END,
        AGENTS_BLOCK_START,
        CONFIG_FILE,
        FILE_LIMIT,
        HASH_METHOD,
        INSTALL_RECORD,
        INSTALL_RECORD_VERSION,
        clean_install_record,
        content_hash,
        extract_block,
        file_hash,
        first_link,
        read_config,
        read_inside,
        read_install_record,
        safe_text,
        use_utf8_output,
    )
    from tool_adapters import guidance_block, load_tool_data, parse_agents, tool_ids  # type: ignore[no-redef]

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = REPO_ROOT / "templates"
TOOL_SCRIPTS = ["validate_work_order.py", "wiki_lint.py", "gp.py"]
TOOL_SCHEMAS = ["work-order.schema.json", "incident.schema.json"]
CONFIG_SCHEMA_VERSION = "1.1"
GP_CONFIG_SCHEMA_VERSIONS = {"1.0", "1.1"}
# Projects installed before install.json existed were installed from this release.
LEGACY_BASELINE_REF = "v0.2.0"
BACKUP_ROOT = ".game-planner/backups"
WIKI_SCHEMA = ".game-wiki/SCHEMA.md"
AGENTS_FILE = "AGENTS.md"
WIKI_DIRS = [
    "raw/sessions", "raw/tool-logs", "raw/screenshots", "raw/playtest-notes",
    "project/systems", "decisions", "incidents", "rules", "experiments",
    "playtests", "verifications", "releases", "handoffs", "_archive",
]
PRODUCTION_DIRS = [
    "work-orders", "impacts", "art", "assets", "balance", "implementation",
    "incidents", "data-validation", "verification", "playtests", "releases",
]
GITATTRIBUTES_FILE = ".gitattributes"
GITATTRIBUTES_START = "# game-planner:start"
GITATTRIBUTES_END = "# game-planner:end"
GITATTRIBUTES_BLOCK = "\n".join(
    [
        GITATTRIBUTES_START,
        "# GamePlanner files keep LF line endings on every OS so hashes and diffs stay stable.",
        ".game-planner/** text=auto eol=lf",
        ".game-wiki/** text=auto eol=lf",
        "docs/foundation/** text=auto eol=lf",
        "docs/game-planner/** text=auto eol=lf",
        ".agents/skills/** text=auto eol=lf",
        GITATTRIBUTES_END,
    ]
)
USER_FILES_NOTE = (
    "User files (contracts, docs/foundation, the project skill, wiki records, "
    "AGENTS.md and the other guidance files outside the GamePlanner block) were not touched."
)


class BootstrapError(Exception):
    """The run was refused before anything was written; the message says why."""


class UpgradeError(BootstrapError):
    """The target cannot be upgraded; the message says why."""


def record_problem_text(problems: list[tuple[str, str]], limit: int = 10) -> str:
    """The install record entries GamePlanner cannot use, one per line (already safe to print)."""
    lines = [f"{INSTALL_RECORD} has entries that GamePlanner did not write and does not use:"]
    lines += [f"- {label}: {reason}" for label, reason in problems[:limit]]
    if len(problems) > limit:
        lines.append(f"... and {len(problems) - limit} more")
    return "\n".join(lines)


# Reading GamePlanner release files ------------------------------------------------


def git_output(repo_root: Path, *args: str) -> bytes | None:
    """Run git in repo_root and return stdout, or None when git is missing or fails."""
    try:
        completed = subprocess.run(["git", "-C", str(repo_root), *args], capture_output=True, check=False)
    except OSError:
        return None
    return completed.stdout if completed.returncode == 0 else None


def is_git_toplevel(repo_root: Path) -> bool:
    output = git_output(repo_root, "rev-parse", "--show-toplevel")
    if output is None:
        return False
    try:
        return Path(output.decode("utf-8").strip()).resolve() == repo_root.resolve()
    except (OSError, ValueError):
        return False


def source_info(repo_root: Path) -> dict[str, Any]:
    """Return the GamePlanner commit and whether it had uncommitted changes (None when unknown)."""
    if not is_git_toplevel(repo_root):
        return {"commit": None, "dirty": None}
    head = git_output(repo_root, "rev-parse", "--verify", "HEAD")
    status = git_output(repo_root, "status", "--porcelain", "--untracked-files=normal")
    return {
        "commit": head.decode("utf-8").strip() if head else None,
        "dirty": None if status is None else bool(status.strip()),
    }


class GamePlannerSource:
    """Read GamePlanner files from the working tree, or from a Git ref with `git show`."""

    def __init__(self, repo_root: Path = REPO_ROOT, ref: str | None = None) -> None:
        self.repo_root = repo_root
        self.ref = ref

    def available(self) -> bool:
        if self.ref is None:
            return True
        return is_git_toplevel(self.repo_root) and git_output(
            self.repo_root, "rev-parse", "--verify", "--quiet", f"{self.ref}^{{commit}}"
        ) is not None

    def read(self, relative: str) -> str | None:
        if self.ref is None:
            try:
                return (self.repo_root / relative).read_text(encoding="utf-8")
            except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
                return None
        data = git_output(self.repo_root, "show", f"{self.ref}:{relative}")
        if data is None:
            return None
        return data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")

    def files(self, folder: str) -> list[str]:
        """Return the files below `folder` as repository-relative POSIX paths."""
        if self.ref is None:
            base = self.repo_root / folder
            if not base.is_dir():
                return []
            return sorted(path.relative_to(self.repo_root).as_posix() for path in base.rglob("*") if path.is_file())
        data = git_output(self.repo_root, "ls-tree", "-r", "-z", "--full-name", "--name-only", self.ref, "--", folder)
        if data is None:
            return []
        return sorted(name for name in data.decode("utf-8").split("\0") if name)


@dataclass
class InstallSet:
    """What one GamePlanner version installs for one project, as text with LF line endings."""

    managed: dict[str, str]
    block: str | None
    wiki_schema: str | None
    documents: dict[str, tuple[str, str]]
    templates: dict[str, str]
    replacements: dict[str, str] = field(default_factory=dict)


def fill(text: str, replacements: dict[str, str]) -> str:
    for key, value in replacements.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def as_installed(text: str) -> str:
    return text.rstrip() + "\n"


def render_template(name: str, replacements: dict[str, str]) -> str:
    return fill((TEMPLATES / name).read_text(encoding="utf-8"), replacements)


def replacements_for(
    slug: str,
    game_title: str,
    engine: str,
    platforms: list[str],
    genre: str,
    source_plan: str | None,
    plan_version: str = "UNSET",
) -> dict[str, str]:
    return {
        "project_slug": slug,
        "game_title": game_title,
        "engine": engine,
        "platforms": ", ".join(platforms) if platforms else "UNSET",
        "genre": genre,
        "source_plan": source_plan or "UNSET",
        "source_plan_version": plan_version,
    }


def document_map(slug: str, with_plan_intake: bool) -> dict[str, str]:
    """User documents made from templates: destination -> template name."""
    mapping = {
        "docs/foundation/GAME_CONTRACT.md": "GAME_CONTRACT.template.md",
        "docs/foundation/CONTEXT.md": "CONTEXT.template.md",
        "docs/foundation/DECISION_LOG.md": "DECISION_LOG.template.md",
        "docs/foundation/RISK_REGISTER.md": "RISK_REGISTER.template.md",
        "docs/foundation/PROTOTYPE_BRIEF.md": "PROTOTYPE_BRIEF.template.md",
        "docs/foundation/GAME_DESIGN_SPEC.md": "GAME_DESIGN_SPEC.template.md",
        f".agents/skills/{slug}-foundation/SKILL.md": "PROJECT_FOUNDATION_SKILL.template.md",
    }
    if with_plan_intake:
        mapping["docs/foundation/PLAN_INTAKE.md"] = "PLAN_INTAKE.template.md"
    return mapping


def build_install_set(
    source: GamePlannerSource,
    replacements: dict[str, str],
    slug: str,
    install_skills: bool,
    with_plan_intake: bool,
) -> InstallSet:
    templates: dict[str, str] = {}
    for relative in source.files("templates"):
        parts = relative.split("/")
        if len(parts) == 2 and fnmatch.fnmatchcase(parts[1], "*.template.*"):
            text = source.read(relative)
            if text is not None:
                templates[parts[1]] = text

    # Managed files: GamePlanner owns them and --upgrade refreshes them.
    managed: dict[str, str] = {}
    for name in TOOL_SCRIPTS:
        text = source.read(f"scripts/{name}")
        if text is not None:
            managed[f".game-planner/tools/{name}"] = as_installed(text)
    for name in TOOL_SCHEMAS:
        text = source.read(f"schemas/{name}")
        if text is not None:
            managed[f".game-planner/schemas/{name}"] = as_installed(text)
    for name in sorted(templates):
        managed[f".game-planner/templates/{name}"] = as_installed(templates[name])
    if install_skills:
        for relative in source.files("skills"):
            parts = relative.split("/")
            if len(parts) == 3 and parts[2] == "SKILL.md":
                text = source.read(relative)
                if text is not None:
                    managed[f".agents/skills/{parts[1]}/SKILL.md"] = as_installed(text)

    documents = {
        destination: (name, as_installed(fill(templates[name], replacements)))
        for destination, name in document_map(slug, with_plan_intake).items()
        if name in templates
    }
    block_template = templates.get("AGENTS_BLOCK.template.md")
    schema_template = templates.get("WIKI_SCHEMA.template.md")
    return InstallSet(
        managed=managed,
        block=fill(block_template, replacements).strip() if block_template is not None else None,
        wiki_schema=as_installed(fill(schema_template, replacements)) if schema_template is not None else None,
        documents=documents,
        templates=templates,
        replacements=replacements,
    )


# Agent tools and their guidance blocks --------------------------------------------


def resolve_agents(value: str | list[str] | None, data: dict[str, Any]) -> list[str]:
    """Turn an --agents value (comma text or a list of ids) into tool ids in their declared order.

    None means the default (codex). Unknown names raise ValueError naming the valid ids.
    """
    if value is not None and not isinstance(value, str):
        value = ",".join(value)
    return parse_agents(value, data)


def recorded_agents(record: dict[str, Any] | None, data: dict[str, Any]) -> list[str]:
    """The agent tools an install record names. Records written before --agents existed mean codex."""
    value = (record or {}).get("agents")
    if value is None:
        return parse_agents(None, data)
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{INSTALL_RECORD} has an invalid agents value: {value!r}")
    return parse_agents(",".join(value), data)


def guidance_targets(
    install: InstallSet, data: dict[str, Any], agents: list[str]
) -> tuple[list[tuple[str, str]], list[str]]:
    """Return ([(file, block)], problems) for one run.

    The AGENTS.md block always comes first; it is the canonical guidance. Each chosen tool whose
    adapter data names a guidance block adds that file with its template rendered.
    """
    targets: list[tuple[str, str]] = []
    problems: list[str] = []
    if install.block is not None:
        targets.append((AGENTS_FILE, install.block))
    for tool in agents:
        spec = guidance_block(data, tool)
        if spec is None or any(relative == spec["file"] for relative, _ in targets):
            continue
        template = install.templates.get(spec["template"])
        if template is None:
            problems.append(f"templates/{spec['template']} is missing from GamePlanner; {spec['file']} got no block")
            continue
        targets.append((spec["file"], fill(template, install.replacements).strip()))
    return targets, problems


def block_owners(data: dict[str, Any]) -> dict[str, list[str]]:
    """Guidance file -> the tool ids whose guidance block lives in it."""
    owners: dict[str, list[str]] = {}
    for tool in tool_ids(data):
        spec = guidance_block(data, tool)
        if spec is not None:
            owners.setdefault(spec["file"], []).append(tool)
    return owners


def valid_slug(value: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value))


def game_planner_version(repo_root: Path = REPO_ROOT) -> str:
    try:
        plugin = json.loads((repo_root / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "unknown"
    return str(plugin.get("version", "unknown"))


def default_skill_sequence() -> list[str]:
    return [f"{i:02d}" for i in range(19)] + ["90"]


def build_config(
    slug: str,
    game_title: str,
    engine: str,
    platforms: list[str],
    genre: str,
    source_plan: str | None,
    install_skills: bool,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    return {
        "schema_version": CONFIG_SCHEMA_VERSION,
        "game_planner_version": game_planner_version(repo_root),
        "project_slug": slug,
        "game_title": game_title,
        "engine": engine,
        "platforms": platforms,
        "genre": genre,
        "created_at": date.today().isoformat(),
        "skill_sequence": default_skill_sequence(),
        "state": {
            "current_stage": "02",
            "contract_status": "draft",
            "source_plan": source_plan,
        },
        "documents": {
            "game_contract": "docs/foundation/GAME_CONTRACT.md",
            "design_spec": "docs/foundation/GAME_DESIGN_SPEC.md",
            "plan_intake": "docs/foundation/PLAN_INTAKE.md" if source_plan else None,
            "foundation_skill": f".agents/skills/{slug}-foundation/SKILL.md",
            "work_orders": "docs/game-planner/work-orders",
            "wiki": ".game-wiki",
        },
        "verification_commands": {
            "build": "UNSET",
            "test": "UNSET",
            "run": "UNSET",
        },
        "tools": {
            "validate_work_order": ".game-planner/tools/validate_work_order.py",
            "wiki_lint": ".game-planner/tools/wiki_lint.py",
            "templates": ".game-planner/templates",
            "schemas": ".game-planner/schemas",
            "gp": ".game-planner/tools/gp.py",
        },
        "skills_installed": install_skills,
    }


def merge_config(old: dict[str, Any], fresh: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Merge config.json key by key for --upgrade and return (merged, changed keys).

    GamePlanner keys are replaced, the project's values and hand-added keys stay, and keys that a
    newer version adds are filled in only when they are missing.
    """
    merged = dict(old)
    changed: list[str] = []
    for key in ("game_planner_version", "tools", "skill_sequence"):
        if merged.get(key) != fresh[key]:
            merged[key] = fresh[key]
            changed.append(key)
    old_schema = old.get("schema_version")
    if isinstance(old_schema, str) and old_schema in GP_CONFIG_SCHEMA_VERSIONS and old_schema != fresh["schema_version"]:
        merged["schema_version"] = fresh["schema_version"]
        changed.append("schema_version")
    for key, value in fresh.items():
        if key not in merged:
            merged[key] = value
            changed.append(f"+{key}")
    documents = merged.get("documents")
    if isinstance(documents, dict):
        documents = dict(documents)
        for key, value in fresh["documents"].items():
            if key not in documents:
                documents[key] = value
                changed.append(f"+documents.{key}")
        merged["documents"] = documents
    return merged, changed


# Planning and applying writes -------------------------------------------------------


def merge_block(existing: str | None, block: str, start: str, end: str, replace: bool) -> tuple[str | None, str]:
    """Put a marked block into a text file and return (new text, action).

    The new text is None when the block exists and `replace` is false. Lines outside the block
    and the file's own line endings stay as they are. A new file uses LF.
    """
    block = block.strip()
    if existing is None:
        return block + "\n", "created"
    newline = "\r\n" if "\r\n" in existing else "\n"
    block = block.replace("\n", newline)
    begin = existing.find(start)
    finish = existing.find(end)
    if begin != -1 and finish > begin:
        if not replace:
            return None, "skipped"
        text = existing[:begin] + block + existing[finish + len(end):]
        action = "replaced"
    else:
        text = existing.rstrip() + newline * 2 + block
        action = "appended"
    return text.rstrip() + newline, action


@dataclass
class Change:
    relative: str
    data: bytes
    note: str = ""
    copy_from: Path | None = None
    existed: bool = False


class Changes:
    """Reads and writes of one run below the target. Nothing touches the disk until apply().

    Every path the run reads, merges, writes or backs up goes through guard(): a path with a link
    (symbolic link or junction) in any part below the target is remembered, and so is an existing
    file whose content cannot be used. apply() refuses the whole run when there are any.
    """

    def __init__(self, target: Path) -> None:
        self.target = target
        self.items: list[Change] = []
        self.skipped: list[str] = []
        self.links: list[str] = []
        self.unusable: dict[str, str] = {}

    def path(self, relative: str) -> Path:
        return self.target.joinpath(*relative.split("/"))

    def guard(self, relative: str) -> bool:
        """True when no part of relative below the target is a link. Links found are remembered."""
        link, error = first_link(self.target, relative)
        if link is not None:
            if link not in self.links:
                self.links.append(link)
            return False
        if error:
            self.unusable.setdefault(relative, error)
            return False
        return True

    def exists(self, relative: str) -> bool:
        return self.guard(relative) and os.path.lexists(self.path(relative))

    def is_file(self, relative: str) -> bool:
        if not self.guard(relative):
            return False
        try:
            return stat.S_ISREG(os.lstat(self.path(relative)).st_mode)
        except OSError:
            return False

    def read_bytes(self, relative: str, strict: bool = True) -> bytes | None:
        """The bytes of an existing regular file, or None. With strict, a file that cannot be read stops the run."""
        if not self.guard(relative):
            return None
        data, problem = read_inside(self.target, relative, FILE_LIMIT)
        if problem and strict:
            self.unusable.setdefault(relative, problem)
        return data

    def read_text(self, relative: str, strict: bool = True) -> str | None:
        """UTF-8 text with its own line endings, or None. With strict, other text stops the run."""
        data = self.read_bytes(relative, strict)
        if data is None:
            return None
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            if strict:
                self.unusable.setdefault(relative, "not UTF-8 text")
            return None

    def hash(self, relative: str, strict: bool = True) -> str | None:
        data = self.read_bytes(relative, strict)
        return None if data is None else content_hash(data)

    def check_writable(self, relative: str) -> bool:
        """True when relative may be written: no link on the way, and it is missing or a regular file.

        Whether it exists is returned through self.exists(); a folder or other non-file in its place
        is remembered as unusable, so the run is refused before anything is written.
        """
        if not self.exists(relative):
            return False
        if not self.is_file(relative):
            self.unusable.setdefault(relative, "exists but is not a regular file (a folder or something else)")
        return True

    def put(self, relative: str, text: str, note: str = "") -> None:
        existed = self.check_writable(relative)
        self.items.append(Change(relative, text.encode("utf-8"), note, existed=existed))

    def write(self, relative: str, text: str, overwrite: bool) -> bool:
        if self.exists(relative) and not overwrite:
            self.skipped.append(relative)
            return False
        self.put(relative, text)
        return True

    def copy(self, relative: str, source: Path, overwrite: bool) -> bool:
        existed = self.exists(relative)
        if existed and not overwrite:
            self.skipped.append(relative)
            return False
        self.check_writable(relative)
        self.items.append(Change(relative, source.read_bytes(), copy_from=source, existed=existed))
        return True

    def block(self, relative: str, block: str, start: str, end: str, replace: bool) -> str:
        text, action = merge_block(self.read_text(relative), block, start, end, replace)
        if text is None:
            self.skipped.append(relative)
        else:
            self.put(relative, text, note=f"GamePlanner block {action}")
        return action

    def planned(self, relative: str) -> bool:
        return any(item.relative == relative for item in self.items)

    def to_back_up(self) -> list[str]:
        """Existing files whose bytes the planned writes would change."""
        result = []
        for item in self.items:
            current = self.read_bytes(item.relative)
            if current is not None and current != item.data:
                result.append(item.relative)
        return result

    def refusal(self) -> str | None:
        """Why the run must not write anything, or None."""
        if not self.links and not self.unusable:
            return None
        lines = []
        if self.links:
            lines.append("these paths in the target are links (symbolic links or junctions), "
                         "and GamePlanner does not read or write through links:")
            lines += [f"- {safe_text(link, 600)}" for link in sorted(self.links)]
        if self.unusable:
            lines.append("these existing paths in the target cannot be used:")
            lines += [f"- {safe_text(relative, 600)}: {reason}" for relative, reason in sorted(self.unusable.items())]
        lines.append("Nothing was changed.")
        if self.links:
            lines.append("Replace each link with a plain file or folder (copy what it points to), then run again.")
        if self.unusable:
            lines.append("Save each file as UTF-8 text, and move away a file that stands where a folder must be "
                         "(or a folder where a file must be), then run again.")
        lines.append("A guidance file of one tool (such as CLAUDE.md or GEMINI.md) can instead be left alone by "
                     "leaving that tool out of --agents, and .gitattributes by running without --gitattributes.")
        return "\n".join(lines)

    def apply(self, dry_run: bool, backup: bool, error: type[BootstrapError] = BootstrapError
              ) -> tuple[Path | None, list[str]]:
        backed_up = self.to_back_up() if backup else []
        backup_dir = next_backup_dir(self.target) if backed_up else None
        if backup_dir is not None:
            backup_relative = backup_dir.relative_to(self.target).as_posix()
            self.guard(f"{BACKUP_ROOT}/.gitignore")
            for relative in backed_up:
                self.guard(f"{backup_relative}/{relative}")
        refusal = self.refusal()
        if refusal:
            raise error(refusal)
        if dry_run:
            return backup_dir, backed_up
        current = self.target
        written = 0
        try:
            self.target.mkdir(parents=True, exist_ok=True)
            if backup_dir is not None:
                for relative in backed_up:
                    destination = backup_dir.joinpath(*relative.split("/"))
                    current = destination
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(self.path(relative), destination)
                ignore = self.path(f"{BACKUP_ROOT}/.gitignore")
                if not os.path.lexists(ignore):
                    current = ignore
                    ignore.write_bytes(b"# Local backups made by GamePlanner bootstrap; not for commits.\n*\n")
            for item in self.items:
                path = self.path(item.relative)
                current = path
                path.parent.mkdir(parents=True, exist_ok=True)
                if item.copy_from is not None:
                    shutil.copy2(item.copy_from, path)
                else:
                    path.write_bytes(item.data)
                written += 1
        except OSError as exc:  # a full disk, a denied write, or a path changed during the run
            backup_text = (f" Backups of the files it would change are in {safe_text(str(backup_dir), 1000)}."
                           if backup_dir is not None and os.path.isdir(backup_dir) else "")
            raise error(
                f"writing {safe_text(str(current), 1000)} failed: {safe_text(exc.strerror or str(exc))}. "
                f"{written} of {len(self.items)} files were written before the run stopped; "
                f"{INSTALL_RECORD} is written last, so it does not describe this run.{backup_text} "
                "Fix the cause (free space, permissions), then run the same command again."
            ) from None
        return backup_dir, backed_up


def next_backup_dir(target: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    candidate = target / BACKUP_ROOT / stamp
    counter = 2
    while os.path.lexists(candidate):
        candidate = target / BACKUP_ROOT / f"{stamp}-{counter}"
        counter += 1
    return candidate


def now_text() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def modified_text(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds")


def dump_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


@dataclass
class Outcome:
    """What a bootstrap or upgrade run did (or, with dry_run, would do)."""

    target: Path
    dry_run: bool = False
    created: list[Path] = field(default_factory=list)
    skipped: list[Path] = field(default_factory=list)
    changes: list[Change] = field(default_factory=list)
    backup_dir: Path | None = None
    backed_up: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    kept: list[tuple[str, str]] = field(default_factory=list)
    manual: list[tuple[str, str, int | None]] = field(default_factory=list)
    missing_documents: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    summary: str = ""
    agents: list[str] = field(default_factory=list)
    previous_agents: list[str] | None = None


def finish(outcome: Outcome, changes: Changes, backup: bool, error: type[BootstrapError] = BootstrapError) -> Outcome:
    """Write the planned changes (or, with dry_run, only check them). Raise `error` when the run is refused."""
    outcome.backup_dir, outcome.backed_up = changes.apply(outcome.dry_run, backup, error)
    outcome.changes = list(changes.items)
    # Absolute paths below the resolved target, as bootstrap() has always returned them.
    outcome.created = [changes.target / item.relative for item in changes.items]
    outcome.skipped = [changes.target / relative for relative in changes.skipped]
    return outcome


# Bootstrap (default and --force) ------------------------------------------------------


def run_bootstrap(
    target: Path,
    slug: str,
    game_title: str,
    engine: str,
    platforms: list[str],
    genre: str,
    force: bool = False,
    plan: Path | None = None,
    install_skills: bool = False,
    *,
    dry_run: bool = False,
    gitattributes: bool = False,
    agents: str | list[str] | None = None,
    repo_root: Path = REPO_ROOT,
) -> Outcome:
    """Install GamePlanner into target. `agents` raises ValueError when it names an unknown tool.

    Raises BootstrapError, before writing anything, when the run would go through a link or must
    merge a file that is not UTF-8 text.
    """
    target = target.resolve()
    outcome = Outcome(target=target, dry_run=dry_run)
    changes = Changes(target)
    tool_data = load_tool_data(repo_root)
    chosen = resolve_agents(agents, tool_data)
    changes.guard(INSTALL_RECORD)
    config_existed = changes.is_file(CONFIG_FILE)
    old_record, record_error = read_install_record(target)
    if old_record is not None:
        old_record, problems = clean_install_record(old_record)
        if problems:
            listed = "; ".join(f"{label} ({reason})" for label, reason in problems[:5])
            more = f"; and {len(problems) - 5} more" if len(problems) > 5 else ""
            old_record = None
            record_error = f"{INSTALL_RECORD} has entries that GamePlanner did not write: {listed}{more}"
    if record_error:
        outcome.notices.append(f"{record_error}; the install record was left as it is")
    # A plain re-run keeps the tools an earlier install chose and adds the ones chosen now.
    effective = chosen
    if old_record is not None and config_existed and not force:
        try:
            earlier = recorded_agents(old_record, tool_data)
        except ValueError as exc:
            earlier = []
            outcome.notices.append(f"{exc}; only --agents was used")
        effective = [tool for tool in tool_ids(tool_data) if tool in chosen or tool in earlier]
        if effective != earlier:
            outcome.previous_agents = earlier
    outcome.agents = effective

    source_plan = None
    plan_entry = None
    if plan is not None:
        plan = plan.resolve()
        try:
            source_plan = plan.relative_to(target).as_posix()
        except ValueError:
            source_plan = f"docs/foundation/source/{plan.name}"
            changes.copy(source_plan, plan, force)
        plan_entry = {"path": source_plan, "sha256": file_hash(plan), "modified_at": modified_text(plan)}
    plan_version = f"sha256:{plan_entry['sha256']}, modified {plan_entry['modified_at']}" if plan_entry else "UNSET"
    replacements = replacements_for(slug, game_title, engine, platforms, genre, source_plan, plan_version)
    install = build_install_set(GamePlannerSource(repo_root), replacements, slug, install_skills, bool(source_plan))

    foundation_skill = f".agents/skills/{slug}-foundation/SKILL.md"
    for destination, (_, text) in install.documents.items():
        changes.write(destination, text, force)
        if destination == foundation_skill and install.wiki_schema is not None:
            changes.write(WIKI_SCHEMA, install.wiki_schema, force)
    # Skills refer to these copies so they keep working outside the GamePlanner repository.
    for destination, text in install.managed.items():
        changes.write(destination, text, force)

    config = build_config(slug, game_title, engine, platforms, genre, source_plan, install_skills, repo_root)
    config_written = changes.write(CONFIG_FILE, dump_json(config), force)
    guidance, problems = guidance_targets(install, tool_data, effective)
    outcome.notices.extend(problems)
    for relative, block in guidance:
        changes.block(relative, block, AGENTS_BLOCK_START, AGENTS_BLOCK_END, force)

    next_action = f"Run 02 INTAKE on {source_plan}." if source_plan else "Complete the Game Contract."
    initial_files = {
        ".game-wiki/index.md": f"# {game_title} Wiki Index\n\n- [Current State](current-state.md)\n- [Timeline](log.md)\n",
        ".game-wiki/log.md": f"# {game_title} Development Log\n\n- {date.today().isoformat()}: GamePlanner bootstrap created.\n",
        ".game-wiki/current-state.md": (
            f"# Current State\n\n- Goal: UNSET\n- Branch: UNSET\n- HEAD SHA: UNSET\n"
            f"- Build ID: UNSET\n- Next safe action: {next_action}\n- Do not touch: UNSET\n"
        ),
    }
    for destination, content in initial_files.items():
        changes.write(destination, as_installed(content), force)
    for directory in WIKI_DIRS:
        changes.write(f".game-wiki/{directory}/.gitkeep", "\n", force)
    for directory in PRODUCTION_DIRS:
        changes.write(f"docs/game-planner/{directory}/.gitkeep", "\n", force)
    if gitattributes:
        changes.block(GITATTRIBUTES_FILE, GITATTRIBUTES_BLOCK, GITATTRIBUTES_START, GITATTRIBUTES_END, force)

    record = bootstrap_record(
        target, changes, install, old_record, record_error, config_existed, force,
        plan_entry if config_written else None, repo_root, guidance, effective,
    )
    if record is not None:
        changes.put(INSTALL_RECORD, dump_json(record), note="install record")
    elif config_existed and old_record is None and record_error is None:
        outcome.notices.append(
            "this project has no install record; run --upgrade to compare its files with the original "
            "release and create one"
        )
    return finish(outcome, changes, backup=force, error=BootstrapError)


def bootstrap_record(
    target: Path,
    changes: Changes,
    install: InstallSet,
    old_record: dict[str, Any] | None,
    record_error: str | None,
    config_existed: bool,
    force: bool,
    plan_entry: dict[str, Any] | None,
    repo_root: Path,
    guidance: list[tuple[str, str]],
    agents: list[str],
) -> dict[str, Any] | None:
    """Return the install record to write, or None to leave it alone.

    A record holds the hash of what GamePlanner put in place. A file that was skipped keeps its old
    entry, or is recorded only when it already equals what this version installs.
    """
    if record_error is not None or (config_existed and old_record is None and not force):
        return None
    keep_old = old_record is not None and config_existed and not force
    old = old_record if keep_old else {}

    def entry(relative: str, new_hash: str, section: str, current: str | None) -> str | None:
        if changes.planned(relative):
            return new_hash
        if relative in (old.get(section) or {}):
            return old[section][relative]
        return new_hash if current == new_hash else None

    managed = {}
    for relative, text in install.managed.items():
        value = entry(relative, content_hash(text), "managed", changes.hash(relative))
        if value is not None:
            managed[relative] = value
    blocks = {}
    for relative, block in guidance:
        current_block = extract_block(changes.read_text(relative) or "")
        value = entry(
            relative, content_hash(block), "blocks",
            content_hash(current_block) if current_block is not None else None,
        )
        if value is not None:
            blocks[relative] = value
    wiki_schema = {}
    if install.wiki_schema is not None:
        value = entry(WIKI_SCHEMA, content_hash(install.wiki_schema), "wiki_schema", changes.hash(WIKI_SCHEMA))
        if value is not None:
            wiki_schema[WIKI_SCHEMA] = value
    documents = dict(old.get("document_templates") or {})
    for relative, (name, _) in install.documents.items():
        if changes.planned(relative) or relative not in documents and changes.hash(relative, strict=False) == content_hash(
            install.documents[relative][1]
        ):
            documents[relative] = {"template": name, "sha256": content_hash(install.templates[name])}

    if keep_old:
        record = dict(old_record)
        record.update(
            agents=agents, managed=managed, blocks=blocks, wiki_schema=wiki_schema, document_templates=documents
        )
        return record
    return {
        "record_version": INSTALL_RECORD_VERSION,
        "game_planner_version": game_planner_version(repo_root),
        "source": source_info(repo_root),
        "installed_at": now_text(),
        "installed_by": "bootstrap_project.py --force" if force else "bootstrap_project.py",
        "hash_method": HASH_METHOD,
        "agents": agents,
        "managed": managed,
        "blocks": blocks,
        "wiki_schema": wiki_schema,
        "document_templates": documents,
        "plan": plan_entry,
    }


def bootstrap(
    target: Path,
    slug: str,
    game_title: str,
    engine: str,
    platforms: list[str],
    genre: str,
    force: bool = False,
    plan: Path | None = None,
    install_skills: bool = False,
    *,
    dry_run: bool = False,
    gitattributes: bool = False,
    agents: str | list[str] | None = None,
    repo_root: Path = REPO_ROOT,
) -> tuple[list[Path], list[Path]]:
    outcome = run_bootstrap(
        target, slug, game_title, engine, platforms, genre, force, plan, install_skills,
        dry_run=dry_run, gitattributes=gitattributes, agents=agents, repo_root=repo_root,
    )
    return outcome.created, outcome.skipped


# Upgrade ------------------------------------------------------------------------------


def added_line_count(old: str | None, new: str) -> int | None:
    if old is None:
        return None
    diff = difflib.ndiff(old.splitlines(), new.splitlines())
    return sum(1 for line in diff if line.startswith("+ "))


def run_upgrade(
    target: Path,
    *,
    dry_run: bool = False,
    gitattributes: bool = False,
    agents: str | list[str] | None = None,
    baseline_ref: str = LEGACY_BASELINE_REF,
    repo_root: Path = REPO_ROOT,
) -> Outcome:
    """Refresh managed files, merge config.json, and leave user files alone.

    The guidance blocks follow the agent tools in the install record (codex when the record has
    none). `agents` replaces that list: blocks for added tools are created, and blocks of tools
    left out stay in their files but are no longer managed.
    """
    target = target.resolve()
    outcome = Outcome(target=target, dry_run=dry_run)
    changes = Changes(target)
    changes.guard(CONFIG_FILE)
    changes.guard(INSTALL_RECORD)
    refusal = changes.refusal()
    if refusal:
        raise UpgradeError(refusal)
    config, problem, found = read_config(target)
    if not found:
        raise UpgradeError(
            f"{safe_text(str(target / CONFIG_FILE), 1000)} does not exist; run the bootstrap without --upgrade first"
        )
    if problem:
        raise UpgradeError(f"cannot read {CONFIG_FILE}: {problem}")
    if not isinstance(config, dict):
        raise UpgradeError(f"{CONFIG_FILE} must contain a JSON object")
    old_record, record_error = read_install_record(target)
    if record_error:
        raise UpgradeError(record_error)
    if old_record is not None:
        old_record, problems = clean_install_record(old_record)
        if problems:
            raise UpgradeError(
                record_problem_text(problems) + "\nNothing was changed. Fix those entries in the record, or delete "
                f"{INSTALL_RECORD} and run --upgrade again: without a record the files are compared with an "
                "earlier GamePlanner release (files that differ are kept) and a new record is written."
            )
    slug = config.get("project_slug")
    if not isinstance(slug, str) or not valid_slug(slug):
        raise UpgradeError(f"{CONFIG_FILE} has no valid project_slug")
    try:
        tool_data = load_tool_data(repo_root)
        recorded = recorded_agents(old_record, tool_data)
        chosen = recorded if agents is None else resolve_agents(agents, tool_data)
    except ValueError as exc:
        raise UpgradeError(str(exc)) from None
    outcome.agents = chosen
    outcome.previous_agents = recorded

    def text(key: str, default: str) -> str:
        value = config.get(key)
        return value if isinstance(value, str) and value else default

    state = config.get("state") if isinstance(config.get("state"), dict) else {}
    source_plan = state.get("source_plan") if isinstance(state.get("source_plan"), str) else None
    platforms = config.get("platforms") if isinstance(config.get("platforms"), list) else []
    platforms = [item for item in platforms if isinstance(item, str)]
    game_title = text("game_title", slug)
    engine = text("engine", "UNSET")
    genre = text("genre", "UNSET")
    install_skills = config.get("skills_installed") is True
    with_plan_intake = bool(source_plan) or changes.is_file("docs/foundation/PLAN_INTAKE.md")
    replacements = replacements_for(slug, game_title, engine, platforms, genre, source_plan)
    new = build_install_set(GamePlannerSource(repo_root), replacements, slug, install_skills, with_plan_intake)

    # The "original" of each file is what GamePlanner put there: from the install record, or for
    # projects installed before records existed, from the baseline release rendered with config values.
    baseline: InstallSet | None = None
    if old_record is not None:
        judged_by = "install record"
        original_managed = dict(old_record["managed"])
        original_blocks = dict(old_record["blocks"])
        original_schema = dict(old_record["wiki_schema"])
        original_templates = {
            relative: entry.get("sha256")
            for relative, entry in (old_record.get("document_templates") or {}).items()
            if isinstance(entry, dict)
        }
    else:
        baseline_source = GamePlannerSource(repo_root, baseline_ref)
        if baseline_source.available():
            baseline = build_install_set(baseline_source, replacements, slug, install_skills, with_plan_intake)
        if baseline is not None and baseline.managed:
            judged_by = f"git show {baseline_ref}"
            original_managed = {relative: content_hash(text) for relative, text in baseline.managed.items()}
            original_blocks = {AGENTS_FILE: content_hash(baseline.block)} if baseline.block is not None else {}
            original_schema = (
                {WIKI_SCHEMA: content_hash(baseline.wiki_schema)} if baseline.wiki_schema is not None else {}
            )
            original_templates = {
                relative: content_hash(baseline.templates[name]) for relative, (name, _) in baseline.documents.items()
            }
        else:
            baseline = None
            judged_by = "nothing (baseline unreadable)"
            original_managed, original_blocks, original_schema, original_templates = {}, {}, {}, {}
            outcome.notices.append(
                f"no install record, and {baseline_ref} could not be read from {repo_root} with git; "
                "existing GamePlanner files that differ from this version were kept"
            )

    record_managed: dict[str, str] = {}

    def judge(relative: str, new_text: str, original: str | None, current: str | None, label: str = "") -> str | None:
        """Plan one managed item and return the hash to record (None when unknown)."""
        new_hash = content_hash(new_text)
        name = label or relative
        if current is None:
            return new_hash  # caller plans the creation
        if current == new_hash:
            outcome.unchanged.append(name)
            return new_hash
        if original is not None and current == original:
            return new_hash  # caller plans the update
        reason = "differs from the GamePlanner original" if original is not None else "no original to compare with"
        outcome.kept.append((name, reason))
        return original

    for relative, managed_text in new.managed.items():
        current = changes.hash(relative)
        value = judge(relative, managed_text, original_managed.get(relative), current)
        if current is None:
            changes.put(relative, managed_text, note="created")
        elif current != content_hash(managed_text) and value == content_hash(managed_text):
            changes.put(relative, managed_text, note="updated")
        if value is not None:
            record_managed[relative] = value
    for relative in sorted(set(original_managed) - set(new.managed)):
        if changes.exists(relative):
            outcome.notices.append(f"{relative} is no longer shipped by GamePlanner; it was left in place")

    record_schema: dict[str, str] = {}
    if new.wiki_schema is not None:
        current = changes.hash(WIKI_SCHEMA)
        original = original_schema.get(WIKI_SCHEMA)
        value = judge(WIKI_SCHEMA, new.wiki_schema, original, current)
        new_hash = content_hash(new.wiki_schema)
        if current is None:
            changes.put(WIKI_SCHEMA, new.wiki_schema, note="created")
        elif current != new_hash and value == new_hash:
            changes.put(WIKI_SCHEMA, new.wiki_schema, note="updated")
        elif current != new_hash and original is not None and original != new_hash:
            old_text = baseline.wiki_schema if baseline is not None else None
            outcome.manual.append((WIKI_SCHEMA, ".game-planner/templates/WIKI_SCHEMA.template.md",
                                   added_line_count(old_text, new.wiki_schema)))
        if value is not None:
            record_schema[WIKI_SCHEMA] = value

    record_blocks: dict[str, str] = {}
    guidance, problems = guidance_targets(new, tool_data, chosen)
    outcome.notices.extend(problems)
    for relative, block in guidance:
        existing = changes.read_text(relative)
        current_block = extract_block(existing) if existing is not None else None
        new_hash = content_hash(block)
        if current_block is None:
            changes.block(relative, block, AGENTS_BLOCK_START, AGENTS_BLOCK_END, replace=False)
            record_blocks[relative] = new_hash
        else:
            value = judge(
                relative, block, original_blocks.get(relative), content_hash(current_block),
                label=f"{relative} (GamePlanner block)",
            )
            if content_hash(current_block) != new_hash and value == new_hash:
                changes.block(relative, block, AGENTS_BLOCK_START, AGENTS_BLOCK_END, replace=True)
            if value is not None:
                record_blocks[relative] = value
    # Blocks of tools that left --agents stay where they are; GamePlanner just stops managing them.
    owners = block_owners(tool_data)
    for relative in sorted(set(original_blocks) - {relative for relative, _ in guidance}):
        if extract_block(changes.read_text(relative, strict=False) or "") is None:
            continue
        tools = ", ".join(owners.get(relative, []))
        if tools:
            reason = f"({tools} not in --agents)"
        else:
            reason = "(no GamePlanner tool writes its guidance there any more)"
        outcome.notices.append(
            f"{relative} keeps its GamePlanner block, but it is no longer managed {reason}; "
            "it was left in place, edit or remove it by hand"
        )

    fresh = build_config(slug, game_title, engine, platforms, genre, source_plan, install_skills, repo_root)
    merged, changed_keys = merge_config(config, fresh)
    if merged != config:
        changes.put(CONFIG_FILE, dump_json(merged), note="merged: " + ", ".join(changed_keys))

    if gitattributes:
        changes.block(GITATTRIBUTES_FILE, GITATTRIBUTES_BLOCK, GITATTRIBUTES_START, GITATTRIBUTES_END, replace=False)

    # User documents are never written. Point at the ones whose template gained or lost lines.
    record_documents: dict[str, dict[str, str]] = {}
    unknown_templates = False
    for relative, (name, _) in new.documents.items():
        if not changes.is_file(relative):
            outcome.missing_documents.append(relative)
            continue
        new_template = content_hash(new.templates[name])
        old_template = original_templates.get(relative)
        if old_template is None:
            unknown_templates = True
        elif old_template != new_template:
            old_text = None
            copy_relative = f".game-planner/templates/{name}"
            if changes.hash(copy_relative, strict=False) == old_template:
                old_text = changes.read_text(copy_relative, strict=False)
            if old_text is None and baseline is not None:
                old_text = baseline.templates.get(name)
            outcome.manual.append((relative, f".game-planner/templates/{name}", added_line_count(old_text, new.templates[name])))
        record_documents[relative] = {"template": name, "sha256": new_template}
    if unknown_templates and old_record is not None:
        outcome.notices.append("some documents have no template entry in the install record; their templates were not compared")

    record = {
        "record_version": INSTALL_RECORD_VERSION,
        "game_planner_version": game_planner_version(repo_root),
        "source": source_info(repo_root),
        "installed_at": now_text(),
        "installed_by": "bootstrap_project.py --upgrade",
        "hash_method": HASH_METHOD,
        "agents": chosen,
        "managed": record_managed,
        "blocks": record_blocks,
        "wiki_schema": record_schema,
        "document_templates": record_documents,
        "plan": old_record.get("plan") if old_record else None,
        "previous": {
            "game_planner_version": old_record.get("game_planner_version") if old_record else None,
            "config_game_planner_version": config.get("game_planner_version"),
            "judged_by": judged_by,
        },
    }
    compared = (
        "game_planner_version", "source", "agents", "managed", "blocks", "wiki_schema", "document_templates", "plan",
    )
    if changes.items or old_record is None or any(record.get(key) != old_record.get(key) for key in compared):
        changes.put(INSTALL_RECORD, dump_json(record), note="install record")

    old_version = (old_record or {}).get("game_planner_version") or f"{config.get('game_planner_version', 'unknown')} (config)"
    outcome.summary = f"{old_version} -> {record['game_planner_version']}, judged by {judged_by}"
    return finish(outcome, changes, backup=True, error=UpgradeError)


# Command line -----------------------------------------------------------------------


def relative_text(outcome: Outcome, path: Path) -> str:
    try:
        return path.resolve().relative_to(outcome.target).as_posix()
    except ValueError:
        return str(path)


def print_backup(outcome: Outcome) -> None:
    if outcome.backup_dir is None:
        return
    where = relative_text(outcome, outcome.backup_dir)
    if outcome.dry_run:
        print(f"Would back up {len(outcome.backed_up)} file(s) to {where}/ before writing:")
    else:
        print(f"Backed up {len(outcome.backed_up)} file(s) to {where}/ before writing:")
    for relative in outcome.backed_up:
        print(f"  {relative}")


def agents_line(outcome: Outcome) -> str:
    now = ", ".join(outcome.agents)
    if outcome.previous_agents is None or outcome.previous_agents == outcome.agents:
        return f"Agents: {now}"
    return f"Agents: {', '.join(outcome.previous_agents) or '(none)'} -> {now}"


def print_bootstrap(outcome: Outcome, plan_given: bool) -> None:
    verb = "would be written" if outcome.dry_run else "written"
    title = "dry run" if outcome.dry_run else "complete"
    print(f"GamePlanner bootstrap {title}: {len(outcome.created)} {verb}, {len(outcome.skipped)} skipped")
    print(agents_line(outcome))
    for item in outcome.changes:
        print(f"+ {safe_text(item.relative, 600)}")
    print_backup(outcome)
    if outcome.skipped:
        print(
            "Existing files were not overwritten. Use --upgrade to refresh GamePlanner files and keep your "
            "documents, or --force only after reviewing them (it overwrites filled-in documents)."
        )
    for notice in outcome.notices:
        print(f"Note: {safe_text(notice, 2000)}")
    if plan_given:
        print("Next: ask the agent to run 02-game-foundation-director in INTAKE mode.")
    if outcome.dry_run:
        print("Dry run: nothing was written.")


def print_upgrade(outcome: Outcome) -> None:
    title = "GamePlanner upgrade dry run" if outcome.dry_run else "GamePlanner upgrade"
    print(f"{title}: {safe_text(outcome.summary, 600)}")
    print(agents_line(outcome))
    print_backup(outcome)
    for item in outcome.changes:
        print(f"{'~' if item.existed else '+'} {item.relative} ({item.note})")
    if not outcome.changes:
        print("Already up to date: nothing to write.")
    print(f"Unchanged GamePlanner files: {len(outcome.unchanged)}")
    if outcome.kept:
        print("Kept because they differ from what GamePlanner installed (compare them by hand; --force overwrites after a backup):")
        for relative, reason in outcome.kept:
            print(f"- {relative}: {reason}")
    if outcome.manual:
        print(
            "Templates changed. 이미 채운 문서에는 반영되지 않는다 "
            "(documents already filled in are not updated). Move the new parts by hand:"
        )
        for relative, template, added in outcome.manual:
            detail = f", {added} line(s) added" if added is not None else ""
            print(f"- {relative} (compare with {template}{detail})")
    if outcome.missing_documents:
        print("Missing user documents (not recreated; run the bootstrap without --upgrade to add missing files):")
        for relative in outcome.missing_documents:
            print(f"- {relative}")
    print(USER_FILES_NOTE)
    for notice in outcome.notices:
        print(f"Note: {safe_text(notice, 2000)}")
    if outcome.dry_run:
        print("Dry run: nothing was written.")


def main(argv: list[str] | None = None) -> int:
    use_utf8_output()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--slug", default=None, help="lowercase kebab-case project id (required unless --upgrade)")
    parser.add_argument("--title", default=None)
    parser.add_argument("--engine", default=None, help="default: UNSET")
    parser.add_argument("--platform", action="append", default=[])
    parser.add_argument("--genre", default=None, help="default: UNSET")
    parser.add_argument(
        "--plan",
        type=Path,
        default=None,
        help="existing design document to take in; copied to docs/foundation/source/ when outside the target",
    )
    parser.add_argument(
        "--install-skills",
        action="store_true",
        help="copy the numbered GamePlanner skills into .agents/skills/ of the target",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite every GamePlanner path, including filled-in documents and config.json; "
        "changed files are backed up to .game-planner/backups/ first",
    )
    parser.add_argument(
        "--upgrade",
        action="store_true",
        help="refresh GamePlanner-managed files and merge config.json; user documents stay untouched",
    )
    parser.add_argument("--dry-run", action="store_true", help="show what would change without writing anything")
    parser.add_argument(
        "--gitattributes",
        action="store_true",
        help="add a block to the target .gitattributes that keeps GamePlanner files LF",
    )
    parser.add_argument(
        "--agents",
        default=None,
        help="comma-separated agent tools to write guidance for (default: codex); "
        "with --upgrade it replaces the tools in the install record",
    )
    args = parser.parse_args(argv)

    if args.upgrade:
        conflicting = [
            flag
            for flag, value in (
                ("--slug", args.slug), ("--title", args.title), ("--engine", args.engine),
                ("--platform", args.platform), ("--genre", args.genre), ("--plan", args.plan),
                ("--install-skills", args.install_skills), ("--force", args.force),
            )
            if value
        ]
        if conflicting:
            print(
                "--upgrade reads the project values from .game-planner/config.json; "
                f"do not combine it with {', '.join(conflicting)}"
            )
            return 2
        try:
            outcome = run_upgrade(
                args.target, dry_run=args.dry_run, gitattributes=args.gitattributes, agents=args.agents
            )
        except UpgradeError as exc:
            print(f"GamePlanner upgrade FAILED: {exc}")
            return 2
        print_upgrade(outcome)
        return 0

    if args.slug is None:
        parser.error("the following arguments are required: --slug")
    if not valid_slug(args.slug):
        print("--slug must use lowercase kebab-case, for example my-game")
        return 2
    if args.plan is not None and not args.plan.is_file():
        print(f"--plan file does not exist: {args.plan}")
        return 2
    try:
        agents = resolve_agents(args.agents, load_tool_data())
    except ValueError as exc:
        print(f"--agents: {exc}")
        return 2
    title = args.title or args.slug.replace("-", " ").title()
    try:
        outcome = run_bootstrap(
            args.target,
            args.slug,
            title,
            args.engine or "UNSET",
            args.platform,
            args.genre or "UNSET",
            args.force,
            args.plan,
            args.install_skills,
            dry_run=args.dry_run,
            gitattributes=args.gitattributes,
            agents=agents,
        )
    except BootstrapError as exc:
        print(f"GamePlanner bootstrap FAILED: {exc}")
        return 2
    print_bootstrap(outcome, args.plan is not None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
