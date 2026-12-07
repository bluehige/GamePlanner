#!/usr/bin/env python3
"""Validate GamePlanner repository structure without third-party packages."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Iterable

from urllib.parse import urlparse

try:
    from . import generate
    from .gp import use_utf8_output
    from .tool_adapters import guidance_block, load_tool_data, tool_ids, tool_terms
except ImportError:
    _HERE = str(Path(__file__).resolve().parent)
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    import generate  # type: ignore[no-redef]
    from gp import use_utf8_output  # type: ignore[no-redef]
    from tool_adapters import guidance_block, load_tool_data, tool_ids, tool_terms  # type: ignore[no-redef]

EXPECTED_STAGES = [f"{i:02d}" for i in range(19)] + ["90"]
REQUIRED_SKILL_HEADINGS = [
    "## 사용 시점",
    "## 입력",
    "## 절차",
    "## 산출물",
    "## 완료 게이트",
]
REQUIRED_ROOT_FILES = [
    "README.md",
    "LICENSE",
    "AGENTS.md",
    "CATALOG.md",
    "THIRD_PARTY_NOTICES.md",
    ".codex-plugin/plugin.json",
    "external/UPSTREAMS.lock.json",
    "schemas/work-order.schema.json",
    "schemas/incident.schema.json",
    "schemas/upstreams.schema.json",
]


def parse_frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    data: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return data
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        data[key.strip()] = value.strip().strip('"\'')
    return {}


def markdown_links(text: str) -> Iterable[str]:
    pattern = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
    for match in pattern.finditer(text):
        target = match.group(1).strip()
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1]
        yield target


def validate_local_links(repo_root: Path) -> list[str]:
    errors: list[str] = []
    for md_path in sorted(repo_root.rglob("*.md")):
        if any(part.startswith(".") and part not in {".github", ".game-wiki"} for part in md_path.parts):
            continue
        text = md_path.read_text(encoding="utf-8")
        for target in markdown_links(text):
            if not target or target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            path_part = target.split("#", 1)[0].split("?", 1)[0]
            if not path_part or "{{" in path_part:
                continue
            resolved = (md_path.parent / path_part).resolve()
            try:
                resolved.relative_to(repo_root.resolve())
            except ValueError:
                errors.append(f"{md_path.relative_to(repo_root)}: link escapes repository: {target}")
                continue
            if not resolved.exists():
                errors.append(f"{md_path.relative_to(repo_root)}: broken local link: {target}")
    return errors


ENTRY_FRONTMATTER_KEYS = ["name", "description"]
DESCRIPTION_LIMIT = 1024


def frontmatter_keys(text: str) -> list[str] | None:
    """Top-level keys of the leading --- block in order, or None when there is no closed block."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    keys: list[str] = []
    for line in lines[1:]:
        if line.strip() == "---":
            return keys
        match = re.match(r"^([A-Za-z0-9_-]+)\s*:", line)
        if match:
            keys.append(match.group(1))
    return None


def validate_entry_skill(repo_root: Path) -> list[str]:
    """Check the entry skill folder (entry/game-planner/) that is installed for every tool."""
    folder = repo_root / generate.ENTRY_DIR
    skill_path = repo_root / generate.ENTRY_SKILL
    where = generate.ENTRY_SKILL
    if not skill_path.is_file():
        return [f"missing entry skill: {where}"]
    errors: list[str] = []
    text = skill_path.read_text(encoding="utf-8")
    keys = frontmatter_keys(text)
    if keys is None:
        errors.append(f"{where}: missing frontmatter")
    elif keys != ENTRY_FRONTMATTER_KEYS:
        errors.append(f"{where}: frontmatter keys must be exactly name and description, found {', '.join(keys)}")
    meta = parse_frontmatter(text)
    if meta.get("name") != folder.name:
        errors.append(f"{where}: name '{meta.get('name', '')}' must match folder name '{folder.name}'")
    description = meta.get("description", "")
    if not description:
        errors.append(f"{where}: missing frontmatter description")
    elif len(description) > DESCRIPTION_LIMIT:
        errors.append(f"{where}: description is {len(description)} characters (limit {DESCRIPTION_LIMIT})")
    for heading in REQUIRED_SKILL_HEADINGS:
        if heading not in text:
            errors.append(f"{where}: missing heading '{heading}'")
    table = text.split("## 단계 대응표", 1)
    if len(table) < 2:
        errors.append(f"{where}: missing heading '## 단계 대응표'")
    else:
        listed = set(re.findall(r"^\|\s*(\d{2})\s*\|", table[1], flags=re.MULTILINE))
        missing = [stage for stage in EXPECTED_STAGES if stage not in listed]
        if missing:
            errors.append(f"{where}: stage table is missing {', '.join(missing)}")
    if not (folder / "scripts" / "status.py").is_file():
        errors.append(f"missing {generate.ENTRY_DIR}/scripts/status.py")
    try:
        problems = generate.check(["entry"], repo_root)
    except ValueError as exc:
        problems = [str(exc)]
    for problem in problems:
        errors.append(f"entry skill generated files: {problem} (run python scripts/generate.py all)")
    return errors


# Folders whose text every tool reads the same way, so they must not name a tool or a tool-only path.
TOOL_NEUTRAL_DIRS = ["skills", "templates", generate.ENTRY_STAGES, generate.ENTRY_TEMPLATES]
UPSTREAM_LOCK = "external/UPSTREAMS.lock.json"


def upstream_repository_names(repo_root: Path) -> list[str]:
    """owner/name of every external repository in the upstream lock (from `repository`, else the URL path)."""
    try:
        lock = json.loads((repo_root / UPSTREAM_LOCK).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    names: set[str] = set()
    for item in lock.get("upstreams", []) if isinstance(lock, dict) else []:
        if not isinstance(item, dict):
            continue
        for value in (item.get("repository"), urlparse(str(item.get("url") or "")).path.strip("/")):
            if isinstance(value, str) and value:
                names.add(value[:-4] if value.endswith(".git") else value)
    return sorted(names, key=len, reverse=True)


def tool_neutral_files(repo_root: Path, data: dict) -> list[Path]:
    """Files checked for tool names: skills, templates and the entry skill, minus the per-tool guidance block templates."""
    block_templates = {block["template"] for block in (guidance_block(data, tool) for tool in tool_ids(data)) if block}
    skipped = {f"{folder}/{name}" for folder in ("templates", generate.ENTRY_TEMPLATES) for name in block_templates}
    files = [repo_root / generate.ENTRY_SKILL]
    for folder in TOOL_NEUTRAL_DIRS:
        base = repo_root / folder
        if base.is_dir():
            files += sorted(path for path in base.rglob("*") if path.is_file() and "__pycache__" not in path.parts)
    return [path for path in files if path.is_file() and path.relative_to(repo_root).as_posix() not in skipped]


def validate_tool_names(repo_root: Path) -> list[str]:
    """Report tool names and tool-only paths in text that every tool shares (plan item 1-4 ②)."""
    try:
        data = load_tool_data(repo_root)
    except ValueError as exc:
        return [f"cannot check tool names: {exc}"]
    terms = sorted({term for names in tool_terms(data).values() for term in names}, key=len, reverse=True)
    term_pattern = re.compile(
        r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(term) for term in terms) + r")(?![A-Za-z0-9])", re.IGNORECASE
    )
    paths = sorted(data["tool_only_paths"], key=len, reverse=True)
    masks = [re.compile(re.escape(name), re.IGNORECASE) for name in upstream_repository_names(repo_root)]
    path_pattern = re.compile("|".join(re.escape(path) for path in paths), re.IGNORECASE) if paths else None

    def blank(match: re.Match[str]) -> str:
        return " " * len(match.group(0))

    errors: list[str] = []
    for path in tool_neutral_files(repo_root, data):
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue
        rel = path.relative_to(repo_root).as_posix()
        for number, line in enumerate(text.splitlines(), start=1):
            for mask in masks:
                line = mask.sub(blank, line)
            hits: list[str] = []
            if path_pattern is not None:
                hits += [match.group(0) for match in path_pattern.finditer(line)]
                line = path_pattern.sub(blank, line)
            hits += [match.group(0) for match in term_pattern.finditer(line)]
            for hit in dict.fromkeys(hits):
                errors.append(
                    f"{rel}:{number}: tool-specific name '{hit}' in text every tool shares; keep skills and "
                    "templates tool-neutral and put per-tool facts in adapters/tools.json or docs/"
                )
    return errors


def load_json(path: Path, errors: list[str]) -> object | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"{path}: invalid JSON: {exc}")
        return None


def validate_repository(repo_root: Path) -> list[str]:
    repo_root = repo_root.resolve()
    errors: list[str] = []

    for rel in REQUIRED_ROOT_FILES:
        if not (repo_root / rel).exists():
            errors.append(f"missing required file: {rel}")

    skills_root = repo_root / "skills"
    if not skills_root.is_dir():
        errors.append("missing skills directory")
        return errors

    stage_to_dir: dict[str, Path] = {}
    skill_names: set[str] = set()
    pattern = re.compile(r"^(\d{2})-(.+)$")

    for directory in sorted(path for path in skills_root.iterdir() if path.is_dir()):
        match = pattern.match(directory.name)
        if not match:
            errors.append(f"invalid skill directory name: {directory.name}")
            continue
        stage, slug = match.groups()
        if stage in stage_to_dir:
            errors.append(f"duplicate stage {stage}: {stage_to_dir[stage].name}, {directory.name}")
        stage_to_dir[stage] = directory

        skill_path = directory / "SKILL.md"
        if not skill_path.exists():
            errors.append(f"{directory.name}: missing SKILL.md")
            continue
        text = skill_path.read_text(encoding="utf-8")
        meta = parse_frontmatter(text)
        for field in ("name", "description"):
            if not meta.get(field):
                errors.append(f"{skill_path.relative_to(repo_root)}: missing frontmatter {field}")
        name = meta.get("name", "")
        if name and name != slug:
            errors.append(f"{skill_path.relative_to(repo_root)}: name '{name}' must match directory slug '{slug}'")
        if name in skill_names:
            errors.append(f"duplicate skill name: {name}")
        if name:
            skill_names.add(name)
        for heading in REQUIRED_SKILL_HEADINGS:
            if heading not in text:
                errors.append(f"{skill_path.relative_to(repo_root)}: missing heading '{heading}'")

    actual_stages = sorted(stage_to_dir)
    missing = [stage for stage in EXPECTED_STAGES if stage not in stage_to_dir]
    extra = [stage for stage in actual_stages if stage not in EXPECTED_STAGES]
    if missing:
        errors.append(f"missing numbered stages: {', '.join(missing)}")
    if extra:
        errors.append(f"unexpected numbered stages: {', '.join(extra)}")

    plugin_path = repo_root / ".codex-plugin/plugin.json"
    if plugin_path.exists():
        plugin = load_json(plugin_path, errors)
        if isinstance(plugin, dict):
            if plugin.get("name") != "game-planner":
                errors.append(".codex-plugin/plugin.json: name must be game-planner")
            if plugin.get("skills") != "./skills/":
                errors.append(".codex-plugin/plugin.json: skills must be ./skills/")
            if plugin.get("repository") != "https://github.com/bluehige/GamePlanner":
                errors.append(".codex-plugin/plugin.json: repository URL mismatch")

    upstream_path = repo_root / "external/UPSTREAMS.lock.json"
    if upstream_path.exists():
        upstream_lock = load_json(upstream_path, errors)
        if isinstance(upstream_lock, dict):
            upstreams = upstream_lock.get("upstreams")
            if not isinstance(upstreams, list) or not upstreams:
                errors.append("external/UPSTREAMS.lock.json: upstreams must be a non-empty array")
            else:
                ids: set[str] = set()
                for index, item in enumerate(upstreams):
                    where = f"external/UPSTREAMS.lock.json upstream[{index}]"
                    if not isinstance(item, dict):
                        errors.append(f"{where}: must be an object")
                        continue
                    for field in ("id", "stage", "url", "ref", "license", "integration", "role"):
                        if not isinstance(item.get(field), str) or not item[field].strip():
                            errors.append(f"{where}: missing non-empty {field}")
                    upstream_id = item.get("id")
                    if isinstance(upstream_id, str):
                        if upstream_id in ids:
                            errors.append(f"{where}: duplicate id {upstream_id}")
                        ids.add(upstream_id)
                    stage = item.get("stage")
                    if isinstance(stage, str) and stage not in EXPECTED_STAGES:
                        errors.append(f"{where}: unknown stage {stage}")
                    url = item.get("url")
                    if isinstance(url, str) and not url.startswith("https://"):
                        errors.append(f"{where}: URL must use https")

    for schema_path in sorted((repo_root / "schemas").glob("*.json")):
        load_json(schema_path, errors)

    errors.extend(validate_entry_skill(repo_root))
    errors.extend(validate_tool_names(repo_root))
    errors.extend(validate_local_links(repo_root))
    return errors


def main(argv: list[str] | None = None) -> int:
    use_utf8_output()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    errors = validate_repository(args.root)
    if errors:
        print(f"GamePlanner validation FAILED with {len(errors)} issue(s):")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"GamePlanner validation PASS: {len(EXPECTED_STAGES)} numbered skills and repository contracts are valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
