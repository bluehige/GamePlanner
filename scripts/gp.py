#!/usr/bin/env python3
"""GamePlanner single entry tool: install status, Work Order validation, and Wiki lint."""

from __future__ import annotations

import argparse
import codecs
import hashlib
import io
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

INSTALL_RECORD = ".game-planner/install.json"
CONFIG_FILE = ".game-planner/config.json"
INSTALL_RECORD_VERSION = 1
HASH_METHOD = "sha256 of the UTF-8 bytes after turning CRLF and CR into LF"
AGENTS_BLOCK_START = "<!-- game-planner:start -->"
AGENTS_BLOCK_END = "<!-- game-planner:end -->"


# Common helpers ---------------------------------------------------------------


def normalize_newlines(data: bytes) -> bytes:
    """Return the bytes with CRLF and lone CR turned into LF."""
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def content_hash(data: bytes | str) -> str:
    """Hash content with LF line endings.

    Git converts line endings on checkout (core.autocrlf), so hashing raw bytes would report
    files as edited when only their line endings differ. Every GamePlanner hash uses this function.
    """
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(normalize_newlines(data)).hexdigest()


def read_bytes_or_none(path: Path) -> bytes | None:
    """Return the file's bytes, or None when it is missing or is a folder."""
    try:
        return path.read_bytes()
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
        return None
    except PermissionError:
        if path.is_dir():  # Windows reports a folder as PermissionError
            return None
        raise


def file_hash(path: Path) -> str | None:
    """Return content_hash of a file, or None when it is missing."""
    data = read_bytes_or_none(path)
    return None if data is None else content_hash(data)


def use_utf8_output() -> None:
    """Write UTF-8 to pipes and files so Korean paths survive Windows code pages such as cp949.

    Consoles already receive Unicode, and an explicit PYTHONIOENCODING is respected.
    """
    if os.environ.get("PYTHONIOENCODING"):
        return
    for stream in (sys.stdout, sys.stderr):
        if not isinstance(stream, io.TextIOWrapper):
            continue
        try:
            current = codecs.lookup(stream.encoding or "").name
        except LookupError:
            current = ""
        if current != "utf-8":
            stream.reconfigure(encoding="utf-8")


def extract_block(text: str, start: str = AGENTS_BLOCK_START, end: str = AGENTS_BLOCK_END) -> str | None:
    """Return the marked block including its markers, or None when the markers are absent."""
    begin = text.find(start)
    finish = text.find(end)
    if begin == -1 or finish <= begin:
        return None
    return text[begin:finish + len(end)]


# Work Order validation ---------------------------------------------------------

WORK_ORDER_ID = re.compile(r"^WO-\d{4}-\d{4}$")
RISK_TIERS = {"low", "medium", "high", "prototype"}


def nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def nonempty_string_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(nonempty_string(item) for item in value)


def validate_work_order(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["root must be a JSON object"]

    work_order_id = data.get("work_order_id")
    if not nonempty_string(work_order_id) or not WORK_ORDER_ID.match(work_order_id):
        errors.append("work_order_id must match WO-YYYY-NNNN")
    if not nonempty_string(data.get("request_summary")):
        errors.append("request_summary must be a non-empty string")

    goal = data.get("interpreted_goal")
    if not isinstance(goal, dict):
        errors.append("interpreted_goal must be an object")
    else:
        for field in ("player_outcome", "system_outcome"):
            if not nonempty_string(goal.get(field)):
                errors.append(f"interpreted_goal.{field} must be a non-empty string")

    for field in ("source_of_truth", "in_scope", "out_of_scope", "acceptance_criteria", "verification"):
        if not nonempty_string_list(data.get(field)):
            errors.append(f"{field} must be a non-empty array of non-empty strings")

    for field in ("affected_systems", "forbidden_changes", "assumptions"):
        value = data.get(field, [])
        if not isinstance(value, list) or not all(nonempty_string(item) for item in value):
            errors.append(f"{field} must be an array of non-empty strings when present")

    risk = data.get("risk_tier")
    if risk not in RISK_TIERS:
        errors.append(f"risk_tier must be one of {', '.join(sorted(RISK_TIERS))}")

    rollback = data.get("rollback")
    if not isinstance(rollback, dict):
        errors.append("rollback must be an object")
    else:
        for field in ("baseline_sha", "strategy"):
            if not nonempty_string(rollback.get(field)):
                errors.append(f"rollback.{field} must be a non-empty string")

    in_scope = {item.strip().casefold() for item in data.get("in_scope", []) if isinstance(item, str)}
    out_scope = {item.strip().casefold() for item in data.get("out_of_scope", []) if isinstance(item, str)}
    overlap = sorted(in_scope & out_scope)
    if overlap:
        errors.append(f"in_scope and out_of_scope overlap: {', '.join(overlap)}")

    if risk in {"medium", "high"} and not data.get("affected_systems"):
        errors.append("medium/high risk work orders require affected_systems")
    if risk == "high" and not data.get("forbidden_changes"):
        errors.append("high risk work orders require forbidden_changes")

    return errors


def check_work_order_file(path: Path) -> int:
    """Validate one Work Order file, print the result, and return the exit code."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Work Order validation FAILED: {exc}")
        return 1
    errors = validate_work_order(data)
    if errors:
        print(f"Work Order validation FAILED with {len(errors)} issue(s):")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"Work Order validation PASS: {data['work_order_id']}")
    return 0


# Wiki lint ---------------------------------------------------------------------

REQUIRED_FILES = ["SCHEMA.md", "index.md", "log.md", "current-state.md"]
REQUIRED_DIRS = [
    "raw", "project", "decisions", "incidents", "rules", "experiments",
    "playtests", "verifications", "releases", "handoffs", "_archive",
]
INCIDENT_ID = re.compile(r"^INC-\d{4}-\d{4}$")
ALLOWED_STATUSES = {
    "draft", "reproduced", "root-caused", "fixed", "verified",
    "rule-candidate", "active-rule", "closed", "superseded",
}
ALLOWED_SEVERITIES = {"minor", "major", "critical"}
REQUIRED_INCIDENT_HEADINGS = [
    "## 요청과 해석", "## 기대와 관찰", "## 재현", "## 근본 원인",
    "## 수정", "## 검증", "## 예방",
]


def parse_frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    data: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return data
        if not line.strip() or line.startswith((" ", "\t", "#")) or ":" not in line:
            continue
        key, value = line.split(":", 1)
        data[key.strip()] = value.strip().strip('"\'')
    return {}


def lint_wiki(wiki_root: Path) -> list[str]:
    wiki_root = wiki_root.resolve()
    errors: list[str] = []
    if not wiki_root.is_dir():
        return [f"wiki root does not exist: {wiki_root}"]

    for name in REQUIRED_FILES:
        path = wiki_root / name
        if not path.is_file():
            errors.append(f"missing required file: {name}")
        elif not path.read_text(encoding="utf-8").strip():
            errors.append(f"required file is empty: {name}")
    for name in REQUIRED_DIRS:
        if not (wiki_root / name).is_dir():
            errors.append(f"missing required directory: {name}/")

    seen_ids: dict[str, Path] = {}
    incidents_dir = wiki_root / "incidents"
    if incidents_dir.is_dir():
        for path in sorted(incidents_dir.glob("*.md")):
            if path.name.startswith("_"):
                continue
            text = path.read_text(encoding="utf-8")
            meta = parse_frontmatter(text)
            for field in ("incident_id", "title", "status", "severity", "occurred_at"):
                if not meta.get(field):
                    errors.append(f"{path.relative_to(wiki_root)}: missing frontmatter {field}")
            incident_id = meta.get("incident_id", "")
            if incident_id and not INCIDENT_ID.match(incident_id):
                errors.append(f"{path.relative_to(wiki_root)}: invalid incident_id {incident_id}")
            if incident_id in seen_ids:
                errors.append(
                    f"duplicate incident_id {incident_id}: "
                    f"{seen_ids[incident_id].relative_to(wiki_root)}, {path.relative_to(wiki_root)}"
                )
            elif incident_id:
                seen_ids[incident_id] = path
            if incident_id and not path.stem.startswith(incident_id):
                errors.append(f"{path.relative_to(wiki_root)}: filename must start with {incident_id}")
            status = meta.get("status")
            if status and status not in ALLOWED_STATUSES:
                errors.append(f"{path.relative_to(wiki_root)}: invalid status {status}")
            severity = meta.get("severity")
            if severity and severity not in ALLOWED_SEVERITIES:
                errors.append(f"{path.relative_to(wiki_root)}: invalid severity {severity}")
            if meta.get("occurred_at") and not re.match(r"^\d{4}-\d{2}-\d{2}$", meta["occurred_at"]):
                errors.append(f"{path.relative_to(wiki_root)}: occurred_at must be YYYY-MM-DD")
            for heading in REQUIRED_INCIDENT_HEADINGS:
                if heading not in text:
                    errors.append(f"{path.relative_to(wiki_root)}: missing heading '{heading}'")
            if status in {"active-rule", "closed"} and "- 결과:" not in text:
                errors.append(f"{path.relative_to(wiki_root)}: terminal incident requires verification result")

    return errors


def check_wiki(wiki_root: Path) -> int:
    """Lint one wiki folder, print the result, and return the exit code."""
    errors = lint_wiki(wiki_root)
    if errors:
        print(f"Wiki lint FAILED with {len(errors)} issue(s):")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"Wiki lint PASS: {wiki_root}")
    return 0


# Install record ----------------------------------------------------------------


def read_install_record(root: Path) -> tuple[dict[str, Any] | None, str | None]:
    """Return (record, error). Both are None when the project has no install record."""
    path = root / INSTALL_RECORD
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, None
    except (OSError, ValueError) as exc:
        return None, f"cannot read {INSTALL_RECORD}: {exc}"
    if not isinstance(data, dict):
        return None, f"{INSTALL_RECORD} must contain a JSON object"
    return data, None


def block_hash(path: Path) -> str | None:
    """Return the hash of the GamePlanner block in a file, or None when the file or block is missing."""
    data = read_bytes_or_none(path)
    if data is None:
        return None
    block = extract_block(data.decode("utf-8"))
    return None if block is None else content_hash(block)


def record_differences(root: Path, record: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Compare managed files and blocks on disk with the record. Return (edited, missing)."""
    edited: list[str] = []
    missing: list[str] = []
    for relative, expected in sorted((record.get("managed") or {}).items()):
        actual = file_hash(root / relative)
        if actual is None:
            missing.append(relative)
        elif actual != expected:
            edited.append(relative)
    for relative, expected in sorted((record.get("blocks") or {}).items()):
        label = f"{relative} (GamePlanner block)"
        actual = block_hash(root / relative)
        if actual is None:
            missing.append(label)
        elif actual != expected:
            edited.append(label)
    return edited, missing


def recorded_agents_text(record: dict[str, Any]) -> str:
    """The agent tools the install record names, as one line. Older records name none and mean codex."""
    agents = record.get("agents")
    if agents is None:
        return "codex (not recorded; installed before --agents existed)"
    if isinstance(agents, list) and all(isinstance(item, str) for item in agents):
        return ", ".join(agents) if agents else "(none)"
    return f"invalid value in the record: {json.dumps(agents, ensure_ascii=False)}"


def find_project_root(start: Path) -> Path | None:
    """Find the nearest folder at or above `start` that holds .game-planner/."""
    for candidate in (start, *start.parents):
        if (candidate / ".game-planner").is_dir():
            return candidate
    here = Path(__file__).resolve()
    if here.parent.name == "tools" and here.parent.parent.name == ".game-planner":
        return here.parents[2]
    return None


def show_project_state(root: Path) -> None:
    """Print the project state from config.json as written. Never fails."""

    def shown(value: Any) -> str:
        return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)

    missing = "(missing in config.json)"
    try:
        config = json.loads((root / CONFIG_FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"Project state: no {CONFIG_FILE}; stage and contract status are unknown")
        return
    except (OSError, ValueError) as exc:
        print(f"Project state: cannot read {CONFIG_FILE}: {exc}")
        return
    if not isinstance(config, dict):
        print(f"Project state: {CONFIG_FILE} must contain a JSON object")
        return
    print(f"Project state: {CONFIG_FILE}")
    state = config.get("state")
    if not isinstance(state, dict):
        state = {}
        print(f"- state: {missing}")
    for key, label in (("current_stage", "Current stage"), ("contract_status", "Contract status"),
                       ("source_plan", "Source plan")):
        print(f"- {label}: {shown(state[key]) if key in state else missing}")
    print(f"- Profile: {shown(config['profile']) if 'profile' in config else '(not set)'}")
    print(f"- Skills installed: {shown(config['skills_installed']) if 'skills_installed' in config else missing}")
    commands = config.get("verification_commands")
    if not isinstance(commands, dict):
        print(f"- Verification commands: {missing}")
    else:
        unset = [name for name, value in commands.items() if value == "UNSET"]
        print(f"- Verification commands still UNSET: {', '.join(unset) if unset else 'none'}")


def show_status(root: Path) -> int:
    code = show_install_record(root)
    show_project_state(root)
    return code


def show_install_record(root: Path) -> int:
    record, error = read_install_record(root)
    if error:
        print(f"GamePlanner status FAILED: {error}")
        return 1
    if record is None:
        print(f"No GamePlanner install record: {root / INSTALL_RECORD}")
        config_path = root / CONFIG_FILE
        if config_path.is_file():
            try:
                config = json.loads(config_path.read_text(encoding="utf-8"))
                version = config.get("game_planner_version", "unknown") if isinstance(config, dict) else "unknown"
            except (OSError, ValueError):
                version = "unreadable"
            print(f"- config.json says game_planner_version {version} (not used to judge the files)")
        print("Run scripts/bootstrap_project.py <target> --upgrade from GamePlanner to compare the files "
              "with the original release and create the record.")
        return 1

    source = record.get("source") or {}
    dirty = {True: "with uncommitted changes", False: "clean"}.get(source.get("dirty"), "unknown state")
    print(f"GamePlanner install record: {INSTALL_RECORD}")
    print(f"- Version: {record.get('game_planner_version', 'unknown')}")
    print(f"- Source commit: {source.get('commit') or 'unknown'} ({dirty})")
    print(f"- Installed at: {record.get('installed_at', 'unknown')} by {record.get('installed_by', 'unknown')}")
    previous = record.get("previous")
    if isinstance(previous, dict):
        old_version = previous.get("game_planner_version") or (
            f"{previous.get('config_game_planner_version') or 'unknown'} (config.json, no install record)"
        )
        print(f"- Upgraded from: {old_version} (files judged by {previous.get('judged_by', 'unknown')})")
    plan = record.get("plan")
    if isinstance(plan, dict):
        print(f"- Plan: {plan.get('path')} sha256:{plan.get('sha256')} modified {plan.get('modified_at')}")
    print(f"- Agents: {recorded_agents_text(record)}")

    edited, missing = record_differences(root, record)
    total = len(record.get("managed") or {}) + len(record.get("blocks") or {})
    print(f"- Managed files: {total - len(edited) - len(missing)} of {total} match the record")
    blocks = record.get("blocks") or {}
    if blocks:
        states = []
        for relative, expected in sorted(blocks.items()):
            actual = block_hash(root / relative)
            if actual is None:
                state = "missing"
            else:
                state = "matches the record" if actual == expected else "differs from the record"
            states.append(f"{relative} {state}")
        print(f"- Guidance blocks: {'; '.join(states)}")
    if edited:
        print("Managed files edited by hand (they differ from the record; --upgrade keeps them):")
        for relative in edited:
            print(f"- {relative}")
    if missing:
        print("Managed files missing:")
        for relative in missing:
            print(f"- {relative}")
    for relative, expected in sorted((record.get("wiki_schema") or {}).items()):
        actual = file_hash(root / relative)
        if actual is None:
            state = "missing"
        elif actual == expected:
            state = "same as the installed original (--upgrade refreshes it)"
        else:
            state = "edited by the project (--upgrade keeps it)"
        print(f"- {relative}: {state}")
    return 0


# Command line ------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    use_utf8_output()
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    status = commands.add_parser(
        "status", help="show the install record, managed files edited by hand, and the project state from config.json",
    )
    status.add_argument(
        "--root", type=Path, default=None,
        help="game repository root (default: the nearest folder with .game-planner/ at or above the current folder)",
    )
    work_order = commands.add_parser("validate-work-order", help="validate a Work Order JSON file")
    work_order.add_argument("path", type=Path)
    wiki = commands.add_parser("wiki-lint", help="lint a .game-wiki directory")
    wiki.add_argument("wiki_root", type=Path, nargs="?", default=Path(".game-wiki"))
    args = parser.parse_args(argv)

    if args.command == "validate-work-order":
        return check_work_order_file(args.path)
    if args.command == "wiki-lint":
        return check_wiki(args.wiki_root)
    root = args.root.resolve() if args.root else find_project_root(Path.cwd().resolve())
    if root is None:
        print(f"No GamePlanner project (.game-planner/) at or above {Path.cwd()}; pass --root.")
        return 1
    return show_status(root)


if __name__ == "__main__":
    sys.exit(main())
