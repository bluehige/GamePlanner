#!/usr/bin/env python3
"""GamePlanner single entry tool: status, record check, Work Order validation, Wiki lint, and Godot check."""

from __future__ import annotations

import argparse
import codecs
import hashlib
import io
import itertools
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

INSTALL_RECORD = ".game-planner/install.json"
CONFIG_FILE = ".game-planner/config.json"
INSTALL_RECORD_VERSION = 1
HASH_METHOD = "sha256 of the UTF-8 bytes after turning CRLF and CR into LF"
AGENTS_BLOCK_START = "<!-- game-planner:start -->"
AGENTS_BLOCK_END = "<!-- game-planner:end -->"


# Untrusted project data ----------------------------------------------------------
#
# A game repository or a skill copy may come from someone else. Its JSON files, file names and
# links are data: they must not make these tools read, write or delete outside the folder, stop
# with a traceback, or send terminal control characters to the screen.

JSON_LIMIT = 2 * 1024 * 1024     # config.json and install.json
FILE_LIMIT = 8 * 1024 * 1024     # other managed files and guidance files
LIST_LIMIT = 50                  # lines per list on the status screen
RECORD_PATH_LIMIT = 512
LINK_PROBLEM = "a link (symbolic link or junction); not read"
_UNSAFE_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Zl", "Zp"})
_DEVICE_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$", "CLOCK$"}
    | {f"{name}{digit}" for name in ("COM", "LPT") for digit in "123456789¹²³"}
)
_LINK_TAGS = frozenset(
    tag for tag in (getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0), getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0)) if tag
)


def _escape(char: str) -> str:
    code = ord(char)
    if code < 0x100:
        return f"\\x{code:02x}"
    if code < 0x10000:
        return f"\\u{code:04x}"
    return f"\\U{code:08x}"


def safe_text(value: Any, limit: int = 200) -> str:
    """One output line for a value that came from a project, a record or the file system.

    Text that is not a string is shown as JSON. Control, format, private-use and separator
    characters (ESC, BEL, line breaks, direction overrides) are written as escapes, and text
    longer than `limit` characters is cut with a note.
    """
    if not isinstance(value, str):
        try:
            value = json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError, RecursionError):
            value = f"<{type(value).__name__} that cannot be shown>"
    cut = len(value) - limit if len(value) > limit else 0
    text = "".join(
        _escape(char) if unicodedata.category(char) in _UNSAFE_CATEGORIES else char for char in value[:limit]
    )
    return f"{text}... ({cut} more characters)" if cut else text


def record_path_problem(relative: Any) -> str | None:
    """Why a path from a record or a skill copy cannot be used, or None when it can.

    Only the string is checked; the file system is not touched. Allowed: a relative path whose
    parts are separated by '/', with no empty, '.' or '..' part, no backslash or colon, no control
    characters, no part ending in a dot or space, and no Windows device name such as NUL or COM1.
    """
    if not isinstance(relative, str):
        return "not a string"
    if not relative:
        return "empty path"
    if len(relative) > RECORD_PATH_LIMIT:
        return f"longer than {RECORD_PATH_LIMIT} characters"
    if any(unicodedata.category(char) in _UNSAFE_CATEGORIES for char in relative):
        return "control character in the path"
    if "\\" in relative:
        return "backslash in the path"
    if ":" in relative:
        return "colon in the path (drive or stream)"
    if relative.startswith("/"):
        return "absolute path"
    for part in relative.split("/"):
        if part == "..":
            return "'..' leaves the folder"
        if part in ("", "."):
            return "empty or '.' part in the path"
        if part[-1] in ". ":
            return "a part ends with a dot or space"
        if part.split(".", 1)[0].rstrip(" ").upper() in _DEVICE_NAMES:
            return "Windows device name in the path"
    return None


def _stat_is_link(info: os.stat_result) -> bool:
    if stat.S_ISLNK(info.st_mode):
        return True
    return getattr(info, "st_reparse_tag", 0) in _LINK_TAGS


def is_link(path: Path | str) -> bool:
    """True for a symbolic link or a Windows junction. Only os.lstat is used; the target is not opened.

    Other Windows reparse points (cloud sync placeholders, deduplicated files) are not links.
    """
    try:
        return _stat_is_link(os.lstat(path))
    except OSError:
        return False


def first_link(root: Path, relative: str) -> tuple[str | None, str | None]:
    """Walk a checked relative path below root with os.lstat. Return (first linked part, error).

    The linked part is a relative path such as ".claude" or ".game-planner/tools". Parts after one
    that does not exist are not looked at. A part above the last one that exists but is not a folder
    (a file where a folder must be) is an error, not "missing". Root itself and the folders above it
    are not checked.
    """
    parts = relative.split("/")
    path = Path(root)
    for index, part in enumerate(parts):
        path = path / part
        shown_part = "/".join(parts[:index + 1])
        try:
            info = os.lstat(path)
        except FileNotFoundError:
            return None, None
        except OSError as exc:  # includes NotADirectoryError
            return None, f"cannot check {shown_part}: {exc.strerror or exc}"
        if _stat_is_link(info):
            return shown_part, None
        if index < len(parts) - 1 and not stat.S_ISDIR(info.st_mode):
            return None, f"{shown_part} is not a folder"
    return None, None


def resolve_inside(root: Path, relative: Any) -> tuple[Path | None, str | None]:
    """Return (path below root, None) or (None, why it cannot be used). Links are never followed."""
    problem = record_path_problem(relative)
    if problem:
        return None, problem
    link, error = first_link(root, relative)
    if error:
        return None, error
    if link is not None:
        return None, LINK_PROBLEM if link == relative else f"{link} is {LINK_PROBLEM}"
    return Path(root).joinpath(*relative.split("/")), None


def read_inside(root: Path, relative: Any, limit: int = FILE_LIMIT) -> tuple[bytes | None, str | None]:
    """Read a regular file below root. Return (bytes, None), (None, None) when it is missing, or (None, why).

    Folders, devices, FIFOs, links and files larger than `limit` bytes are not read.
    """
    path, problem = resolve_inside(root, relative)
    if path is None:
        return None, problem
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None, None
    except OSError as exc:
        return None, f"cannot read: {exc.strerror or exc}"
    if stat.S_ISDIR(info.st_mode):
        return None, "a folder, not a file"
    if not stat.S_ISREG(info.st_mode):
        return None, "not a regular file"
    if info.st_size > limit:
        return None, f"larger than {limit // (1024 * 1024)} MB"
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        handle = os.fdopen(os.open(path, flags), "rb")
        with handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                return None, "not a regular file"
            data = handle.read(limit + 1)
    except OSError as exc:
        return None, f"cannot read: {exc.strerror or exc}"
    if len(data) > limit:
        return None, f"larger than {limit // (1024 * 1024)} MB"
    return data, None


def parse_json(data: bytes) -> tuple[Any, str | None]:
    """Parse JSON bytes. Return (value, None) or (None, why). Never raises."""
    try:
        return json.loads(data.decode("utf-8")), None
    except UnicodeDecodeError:
        return None, "not UTF-8 text"
    except RecursionError:
        return None, "JSON nested too deeply"
    except ValueError as exc:
        return None, f"not valid JSON ({safe_text(str(exc))})"


RECORD_MAPS = ("managed", "blocks", "wiki_schema")
RECORD_OBJECTS = ("source", "previous", "plan", "document_templates")


def clean_install_record(record: dict[str, Any]) -> tuple[dict[str, Any], list[tuple[str, str]]]:
    """Check the types and paths of an install record. Return (usable copy, [(entry, problem)]).

    managed, blocks and wiki_schema keep only {checked path: hash string} entries; source, previous,
    plan and document_templates are kept only as objects. A document_templates value that is not an
    object is a problem, because --upgrade judges documents by it; the others are just dropped.
    """
    clean = dict(record)
    problems: list[tuple[str, str]] = []
    for key in RECORD_MAPS:
        value = record.get(key)
        entries: dict[str, str] = {}
        if value is not None and not isinstance(value, dict):
            problems.append((key, f"must be an object of path: hash text, found {safe_text(value, 60)}"))
        elif isinstance(value, dict):
            for relative, expected in value.items():
                problem = record_path_problem(relative)
                if problem is None and not isinstance(expected, str):
                    problem = "the recorded hash is not text"
                if problem:
                    label = f"{relative} (GamePlanner block)" if key == "blocks" else relative
                    problems.append((f"{key}: {safe_text(label, 600)}", problem))
                else:
                    entries[relative] = expected
        clean[key] = entries
    for key in RECORD_OBJECTS:
        value = record.get(key)
        if value is not None and not isinstance(value, dict):
            if key == "document_templates":
                problems.append((key, f"must be an object, found {safe_text(value, 60)}"))
            clean[key] = None
    return clean, problems


def python_command() -> str:
    """The name of the running interpreter for printed commands (python, python3, ...)."""
    name = Path(sys.executable or "").name
    if name.lower().endswith(".exe"):
        name = name[:-4]
    return name or "python"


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
    """Return content_hash of a file, or None when it is missing.

    For files the user names on the command line. Files a project or record names are read
    with read_inside(), which does not follow links.
    """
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


# Text that fills a required field without deciding anything. The whole item must match.
FILLER = frozenset({
    "tbd", "todo", "unset", "none", "n/a", "na", "null", "unknown", "placeholder", "test", "tests", "ok", "done",
    "works", "it works", "as expected", "없음", "미정", "추후", "추후 결정", "나중에", "작성 예정", "해당 없음",
    "테스트", "확인", "검증", "정상", "정상 동작", "정상 작동", "정상 동작한다", "정상 작동한다", "잘 된다", "잘 동작한다",
})
FILLER_MARKER = re.compile(r"^(?:<[^<>]*>|\{\{[^{}]*\}\}|\[[^\[\]]*\]|(?:TBD|TODO|UNSET)\s*(?:[:(,-].*)?)$", re.DOTALL)


def is_filler(value: str) -> bool:
    """True when a text says nothing: one letter, one letter repeated, a stock word, or an unfilled marker."""
    text = " ".join(value.split()).strip(" .!-").casefold()
    letters = [char for char in text if char.isalnum()]
    return len(set(letters)) < 2 or text in FILLER or bool(FILLER_MARKER.match(value.strip()))


def filler_fields(data: dict[str, Any]) -> list[str]:
    """Name the required Work Order fields that hold filler text."""
    goal = data.get("interpreted_goal")
    goal = goal if isinstance(goal, dict) else {}
    rollback = data.get("rollback")
    rollback = rollback if isinstance(rollback, dict) else {}
    texts = [
        ("request_summary", data.get("request_summary")),
        ("interpreted_goal.player_outcome", goal.get("player_outcome")),
        ("interpreted_goal.system_outcome", goal.get("system_outcome")),
        ("rollback.baseline_sha", rollback.get("baseline_sha")),
        ("rollback.strategy", rollback.get("strategy")),
    ]
    for field in ("source_of_truth", "in_scope", "out_of_scope", "acceptance_criteria", "verification"):
        items = data.get(field)
        if isinstance(items, list):
            texts += [(f"{field}[{index}]", item) for index, item in enumerate(items)]
    return [f"{field} is filler text: {safe_text(value, 60)}"
            for field, value in texts if nonempty_string(value) and is_filler(value)]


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
    if not isinstance(risk, str) or risk not in RISK_TIERS:
        risk = None
        errors.append(f"risk_tier must be one of {', '.join(sorted(RISK_TIERS))}")

    rollback = data.get("rollback")
    if not isinstance(rollback, dict):
        errors.append("rollback must be an object")
    else:
        for field in ("baseline_sha", "strategy"):
            if not nonempty_string(rollback.get(field)):
                errors.append(f"rollback.{field} must be a non-empty string")

    in_scope, out_scope = (
        {item.strip().casefold() for item in data[field] if isinstance(item, str)}
        if isinstance(data.get(field), list) else set() for field in ("in_scope", "out_of_scope")
    )
    overlap = sorted(in_scope & out_scope)
    if overlap:
        errors.append(f"in_scope and out_of_scope overlap: {', '.join(overlap)}")

    if risk in {"medium", "high"} and not data.get("affected_systems"):
        errors.append("medium/high risk work orders require affected_systems")
    if risk == "high" and not data.get("forbidden_changes"):
        errors.append("high risk work orders require forbidden_changes")

    errors.extend(filler_fields(data))
    return errors


def check_work_order_file(path: Path) -> int:
    """Validate one Work Order file, print the result, and return the exit code."""
    try:
        data, problem = parse_json(path.read_bytes())
    except OSError as exc:
        data, problem = None, str(exc)
    if problem:
        print(f"Work Order validation FAILED: {safe_text(str(path), 1000)}: {safe_text(problem, 1000)}")
        return 1
    errors = validate_work_order(data)
    if errors:
        print(f"Work Order validation FAILED with {len(errors)} issue(s):")
        for error in errors:
            print(f"- {safe_text(error, 1000)}")
        return 1
    print(f"Work Order validation PASS: {safe_text(data['work_order_id'])}")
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
            continue
        try:
            if not path.read_text(encoding="utf-8").strip():
                errors.append(f"required file is empty: {name}")
        except (OSError, ValueError) as exc:
            errors.append(f"cannot read {name}: {exc}")
    for name in REQUIRED_DIRS:
        if not (wiki_root / name).is_dir():
            errors.append(f"missing required directory: {name}/")

    seen_ids: dict[str, Path] = {}
    incidents_dir = wiki_root / "incidents"
    if incidents_dir.is_dir():
        for path in sorted(incidents_dir.glob("*.md")):
            if path.name.startswith("_"):
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, ValueError) as exc:
                errors.append(f"{path.relative_to(wiki_root)}: cannot read ({exc})")
                continue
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


STATE_CHAR_LIMIT = 3000
STATE_LINE_LIMIT = 80


def state_size_warning(text: str) -> str | None:
    """Every session reads current-state.md first, so it must stay a short snapshot, not a history."""
    chars, lines = len(text), len(text.splitlines())
    if chars <= STATE_CHAR_LIMIT and lines <= STATE_LINE_LIMIT:
        return None
    return (f"current-state.md is {chars:,} characters in {lines:,} lines (guide: {STATE_CHAR_LIMIT:,} characters, "
            f"{STATE_LINE_LIMIT} lines); keep only the present state and move the history to handoffs/")


def check_wiki(wiki_root: Path) -> int:
    """Lint one wiki folder, print the result, and return the exit code."""
    errors = lint_wiki(wiki_root)
    if errors:
        print(f"Wiki lint FAILED with {len(errors)} issue(s):")
        for error in errors:
            print(f"- {safe_text(error, 1000)}")
        return 1
    print(f"Wiki lint PASS: {safe_text(str(wiki_root), 1000)}")
    warning = state_size_warning((wiki_root / "current-state.md").read_text(encoding="utf-8"))
    if warning:
        print(f"Warning: {warning}")
    return 0


# Install record ----------------------------------------------------------------


def read_install_record(root: Path) -> tuple[dict[str, Any] | None, str | None]:
    """Return (record, error). Both are None when the project has no install record.

    The record is read only as a regular file below root, never through a link. Its entries are
    not checked here; see clean_install_record().
    """
    data, problem = read_inside(root, INSTALL_RECORD, JSON_LIMIT)
    if data is None and problem is None:
        return None, None
    if problem is None:
        data, problem = parse_json(data)
    if problem:
        return None, f"cannot read {INSTALL_RECORD}: {problem}"
    if not isinstance(data, dict):
        return None, f"{INSTALL_RECORD} must contain a JSON object"
    return data, None


def read_config(root: Path) -> tuple[Any, str | None, bool]:
    """Return (config.json value, problem, found) without following links or raising."""
    data, problem = read_inside(root, CONFIG_FILE, JSON_LIMIT)
    if data is None and problem is None:
        return None, None, False
    if problem is None:
        data, problem = parse_json(data)
    return data, problem, True


def compare_record(root: Path, record: dict[str, Any]) -> dict[str, Any]:
    """Compare the files and blocks a checked record names with the disk.

    Return {"matched", "edited", "missing", "not_read", "blocks", "wiki_schema"}. Entries that cannot
    be read (a bad path, a link, not a regular file, too large, not UTF-8) are only listed in
    not_read with the reason; they are not counted as matching, edited or missing.
    """
    result: dict[str, Any] = {
        "matched": 0, "edited": [], "missing": [], "not_read": [], "blocks": [], "wiki_schema": [],
    }
    for relative, expected in sorted(record["managed"].items()):
        data, problem = read_inside(root, relative, FILE_LIMIT)
        if problem:
            result["not_read"].append((relative, problem))
        elif data is None:
            result["missing"].append(relative)
        elif content_hash(data) != expected:
            result["edited"].append(relative)
        else:
            result["matched"] += 1
    for relative, expected in sorted(record["blocks"].items()):
        label = f"{relative} (GamePlanner block)"
        data, problem = read_inside(root, relative, FILE_LIMIT)
        block = None
        if problem is None and data is not None:
            try:
                block = extract_block(data.decode("utf-8"))
            except UnicodeDecodeError:
                problem = "not UTF-8 text; block not read"
        if problem:
            result["not_read"].append((label, problem))
            result["blocks"].append(f"{relative} not read")
        elif block is None:
            result["missing"].append(label)
            result["blocks"].append(f"{relative} missing")
        elif content_hash(block) != expected:
            result["edited"].append(label)
            result["blocks"].append(f"{relative} differs from the record")
        else:
            result["matched"] += 1
            result["blocks"].append(f"{relative} matches the record")
    for relative, expected in sorted(record["wiki_schema"].items()):
        data, problem = read_inside(root, relative, FILE_LIMIT)
        if problem:
            result["not_read"].append((relative, problem))
            continue
        if data is None:
            state = "missing"
        elif content_hash(data) == expected:
            state = "same as the installed original (--upgrade refreshes it)"
        else:
            state = "edited by the project (--upgrade keeps it)"
        result["wiki_schema"].append((relative, state))
    return result


def recorded_agents_text(record: dict[str, Any]) -> str:
    """The agent tools the install record names, as one line. Older records name none and mean codex."""
    agents = record.get("agents")
    if agents is None:
        return "codex (not recorded; installed before --agents existed)"
    if isinstance(agents, list) and all(isinstance(item, str) for item in agents):
        return safe_text(", ".join(agents)) if agents else "(none)"
    return f"invalid value in the record: {safe_text(agents)}"


def find_project_root(start: Path) -> Path | None:
    """Find the nearest folder at or above `start` that holds .game-planner/."""
    for candidate in (start, *start.parents):
        if (candidate / ".game-planner").is_dir():
            return candidate
    here = Path(__file__).resolve()
    if here.parent.name == "tools" and here.parent.parent.name == ".game-planner":
        return here.parents[2]
    return None


def print_list(title: str, items: list[str], limit: int = LIST_LIMIT) -> None:
    """Print a title and up to `limit` lines, then how many more there are."""
    print(title)
    for item in items[:limit]:
        print(f"- {item}")
    if len(items) > limit:
        print(f"... and {len(items) - limit} more")


def show_project_state(root: Path) -> None:
    """Print the project state from config.json as written. Never fails."""
    missing = "(missing in config.json)"
    config, problem, found = read_config(root)
    if not found:
        print(f"Project state: no {CONFIG_FILE}; stage and contract status are unknown")
        return
    if problem:
        print(f"Project state: cannot read {CONFIG_FILE}: {problem}")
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
        print(f"- {label}: {safe_text(state[key]) if key in state else missing}")
    print(f"- Profile: {safe_text(config['profile']) if 'profile' in config else '(not set)'}")
    print(f"- Skills installed: {safe_text(config['skills_installed']) if 'skills_installed' in config else missing}")
    commands = config.get("verification_commands")
    if not isinstance(commands, dict):
        print(f"- Verification commands: {missing}")
    else:
        unset = [name for name, value in commands.items() if value == "UNSET"]
        print(f"- Verification commands still UNSET: {safe_text(', '.join(unset)) if unset else 'none'}")


# Project records -----------------------------------------------------------------
#
# What the project says about itself (state.current_stage) is written by hand and goes stale. These
# checks look at the records on disk instead. They only read files, never run project code, and
# report what is there or missing; they cannot tell whether a record is true.

RECORDS = "docs/game-planner"
WIKI_DIR = ".game-wiki"
RECORD_FILES_LIMIT = 5000
RECORD_TEXT_LIMIT = 256 * 1024
RECORD_HEAD = 1000               # a record names the Work Orders it covers in its path or near the top
UNPLAYED_LIMIT = 3               # Work Orders written before a missing human play record is a warning
WORK_ORDER_MENTION = re.compile(r"WO-\d{4}-\d{4}(?!\d)")
PLAYED_BY = re.compile(r"^[ \t]*[-*]?[ \t]*(?:Played by|플레이한 사람)[ \t]*:[ \t]*(.*)$", re.MULTILINE | re.IGNORECASE)
NOT_A_PERSON = re.compile(r"\b(?:ai|bots?|agents?|none|auto|automated|headless|tbd|unset)\b|자동|에이전트|없음|미정|봇", re.IGNORECASE)
PLAY_PLANS = {"TEST_PLAN.md", "PARTICIPANT_MATRIX.md", "EVIDENCE_INDEX.md", "README.md", "index.md"}


def list_records(root: Path, relative: str) -> list[str]:
    """Paths of the regular files below a project folder, without following links. Never fails."""
    found: list[str] = []
    waiting = [relative]
    folders = 0
    while waiting and len(found) < RECORD_FILES_LIMIT and folders < RECORD_FILES_LIMIT:
        folder = waiting.pop()
        folders += 1
        path, _ = resolve_inside(root, folder)
        if path is None:
            continue
        try:
            with os.scandir(path) as entries:
                for entry in sorted(entries, key=lambda item: item.name):
                    if entry.name.startswith(".") or is_link(entry.path):
                        continue
                    child = f"{folder}/{entry.name}"
                    if entry.is_dir(follow_symlinks=False):
                        waiting.append(child)
                    elif entry.is_file(follow_symlinks=False):
                        found.append(child)
        except OSError:
            continue
    return sorted(found[:RECORD_FILES_LIMIT])


def read_record_text(root: Path, relative: str, limit: int = RECORD_TEXT_LIMIT) -> str:
    data, _ = read_inside(root, relative, limit)
    return "" if data is None else data.decode("utf-8", errors="replace")


def covered_work_orders(root: Path, files: list[str]) -> set[str]:
    """Work Order IDs that records name in their path or in their first lines."""
    covered: set[str] = set()
    for relative in files:
        covered.update(WORK_ORDER_MENTION.findall(relative))
        if relative.lower().endswith((".md", ".json", ".yaml", ".yml", ".txt")):
            covered.update(WORK_ORDER_MENTION.findall(read_record_text(root, relative)[:RECORD_HEAD]))
    return covered


def played_by_person(text: str) -> bool | None:
    """True or False from the "Played by" line; None when the record has no such line."""
    line = PLAYED_BY.search(text)
    if line is None:
        return None
    name = line.group(1).strip()
    return bool(name) and not name.startswith(("(", "<", "[")) and not NOT_A_PERSON.search(name)


def configured_folder(documents: Any, key: str, default: str) -> str:
    value = documents.get(key) if isinstance(documents, dict) else None
    return value if isinstance(value, str) and record_path_problem(value) is None else default


def read_records(root: Path) -> dict[str, Any]:
    """Collect the project's records and the warnings they give. Reads only; never fails."""
    config, _, _ = read_config(root)
    config = config if isinstance(config, dict) else {}
    documents = config.get("documents")
    wiki = configured_folder(documents, "wiki", WIKI_DIR)
    warnings: list[str] = []

    orders: dict[str, str] = {}
    for relative in list_records(root, configured_folder(documents, "work_orders", f"{RECORDS}/work-orders")):
        if not relative.endswith(".json"):
            continue
        data, problem = read_inside(root, relative, JSON_LIMIT)
        value, problem = (None, problem) if data is None else parse_json(data)
        errors = [problem or "cannot read"] if problem or data is None else validate_work_order(value)
        if errors:
            more = f" (and {len(errors) - 1} more)" if len(errors) > 1 else ""
            warnings.append(f"Work Order does not pass validation: {safe_text(relative, 600)}: "
                            f"{safe_text(errors[0], 300)}{more}")
        if isinstance(value, dict) and isinstance(value.get("work_order_id"), str):
            if WORK_ORDER_ID.match(value["work_order_id"]):
                risk = value.get("risk_tier")
                orders[value["work_order_id"]] = risk if isinstance(risk, str) and risk in RISK_TIERS else "unknown"

    impacts = covered_work_orders(root, list_records(root, f"{RECORDS}/impacts"))
    verification_files = list_records(root, f"{RECORDS}/verification") + list_records(root, f"{wiki}/verifications")
    verified = covered_work_orders(root, verification_files)
    risky = sorted(key for key, risk in orders.items() if risk in {"medium", "high"})
    no_impact = [key for key in risky if key not in impacts]
    not_verified = sorted(key for key in orders if key not in verified)

    plays = {"person": 0, "not stated": 0, "not a person": 0}
    for relative in list_records(root, f"{wiki}/playtests") + list_records(root, f"{RECORDS}/playtests"):
        name = relative.rsplit("/", 1)[-1]
        if not name.endswith(".md") or name in PLAY_PLANS or name.startswith("_"):
            continue
        person = played_by_person(read_record_text(root, relative))
        plays["not stated" if person is None else "person" if person else "not a person"] += 1
    played = plays["person"] + plays["not stated"]

    state = config.get("state")
    state = state if isinstance(state, dict) else {}
    stage, contract = state.get("current_stage"), state.get("contract_status")
    product = sorted(key for key, risk in orders.items() if risk != "prototype")
    if isinstance(stage, str) and re.fullmatch(r"0[0-5]", stage) and product:
        warnings.append(f"Stage mismatch: config.json says stage {stage}, but {len(product)} product Work Order(s) exist "
                        f"(stage 06 or later). Update state.current_stage")
    if product and isinstance(contract, str) and contract != "approved":
        warnings.append(f"Contract mismatch: contract_status is {safe_text(contract, 60)}, but {len(product)} product "
                        "Work Order(s) exist")
    if no_impact:
        warnings.append(f"No impact analysis found for {len(no_impact)} of {len(risky)} medium/high Work Order(s): "
                        f"{shorten(no_impact)}")
    if not_verified:
        warnings.append(f"No verification record found for {len(not_verified)} of {len(orders)} Work Order(s) (finished work "
                        f"needs one): {shorten(not_verified)}")
    if len(product) >= UNPLAYED_LIMIT and not played:
        warnings.append(f"Not yet played by a person: {len(product)} product Work Order(s) and no human play record in "
                        f"{wiki}/playtests/ (template: PLAY_RECORD.template.md)")
    size = None
    data, problem = read_inside(root, f"{wiki}/current-state.md")
    if problem:
        warnings.append(f"current-state.md: {problem}")
    elif data is not None:
        size = state_size_warning(data.decode("utf-8", errors="replace"))
    if size:
        warnings.append(size)
    return {"orders": len(orders), "risky": len(risky), "impact": len(risky) - len(no_impact),
            "verified": len(orders) - len(not_verified), "plays": plays, "warnings": warnings}


def shorten(names: list[str], limit: int = 5) -> str:
    return ", ".join(names[:limit]) + (f", ... and {len(names) - limit} more" if len(names) > limit else "")


def print_record_counts(found: dict[str, Any]) -> None:
    plays = found["plays"]
    print(f"- Work Orders: {found['orders']}; with a verification record: {found['verified']}; "
          f"medium/high with an impact analysis: {found['impact']} of {found['risky']}")
    print(f"- Play records: {plays['person']} by a person, {plays['not stated']} that do not say who played, "
          f"{plays['not a person']} without a person")


def show_records(root: Path) -> None:
    """The records part of the status screen."""
    found = read_records(root)
    print("Project records (counted from files):")
    print_record_counts(found)
    if found["warnings"]:
        print_list(f"Record warnings ({len(found['warnings'])}):", found["warnings"], 8)
    else:
        print("- Record warnings: none")


def check_records(root: Path, strict: bool = False) -> int:
    """Print every record warning. Warnings do not fail the check unless strict is set."""
    if not (root / ".game-planner").is_dir():
        print(f"Record check FAILED: no .game-planner/ in {safe_text(str(root), 1000)}")
        return 2
    found = read_records(root)
    print(f"Record check: {safe_text(str(root), 1000)}")
    print_record_counts(found)
    if not found["warnings"]:
        print("Record check: no warnings. This looks at files only; it does not prove that the records are true.")
        return 0
    print_list(f"Record check: {len(found['warnings'])} warning(s)", found["warnings"], 200)
    return 1 if strict else 0


def show_status(root: Path) -> int:
    code = show_install_record(root)
    show_project_state(root)
    show_records(root)
    return code


def show_install_record(root: Path) -> int:
    record, error = read_install_record(root)
    if error:
        print(f"GamePlanner status FAILED: {error}")
        return 1
    if record is None:
        print(f"No GamePlanner install record: {safe_text(str(root / INSTALL_RECORD), 1000)}")
        config, problem, found = read_config(root)
        if found:
            if problem:
                version = f"unreadable ({problem})"
            elif isinstance(config, dict):
                version = safe_text(config.get("game_planner_version", "unknown"))
            else:
                version = "unknown"
            print(f"- config.json says game_planner_version {version} (not used to judge the files)")
        print("Run scripts/bootstrap_project.py <target> --upgrade from GamePlanner to compare the files "
              "with the original release and create the record.")
        return 1

    record, problems = clean_install_record(record)
    source = record.get("source") or {}
    dirty = source.get("dirty")
    dirty_text = "with uncommitted changes" if dirty is True else "clean" if dirty is False else "unknown state"
    print(f"GamePlanner install record: {INSTALL_RECORD}")
    print(f"- Version: {safe_text(record.get('game_planner_version', 'unknown'))}")
    print(f"- Source commit: {safe_text(source.get('commit') or 'unknown')} ({dirty_text})")
    print(f"- Installed at: {safe_text(record.get('installed_at', 'unknown'))} "
          f"by {safe_text(record.get('installed_by', 'unknown'))}")
    previous = record.get("previous")
    if isinstance(previous, dict):
        old_version = safe_text(previous.get("game_planner_version")) if previous.get("game_planner_version") else (
            f"{safe_text(previous.get('config_game_planner_version') or 'unknown')} (config.json, no install record)"
        )
        print(f"- Upgraded from: {old_version} (files judged by {safe_text(previous.get('judged_by', 'unknown'))})")
    plan = record.get("plan")
    if isinstance(plan, dict):
        print(f"- Plan: {safe_text(plan.get('path'), 600)} sha256:{safe_text(plan.get('sha256'))} "
              f"modified {safe_text(plan.get('modified_at'))}")
    print(f"- Agents: {recorded_agents_text(record)}")

    found = compare_record(root, record)
    not_read = [(safe_text(label, 600), reason) for label, reason in problems]
    not_read += [(safe_text(label, 600), reason) for label, reason in found["not_read"]]
    total = found["matched"] + len(found["edited"]) + len(found["missing"])
    line = f"- Managed files: {found['matched']} of {total} match the record"
    if not_read:
        line += f"; {len(not_read)} record entries not read (listed below)"
    print(line)
    if found["blocks"]:
        print(f"- Guidance blocks: {'; '.join(safe_text(state, 600) for state in found['blocks'])}")
    if found["edited"]:
        print_list("Managed files edited by hand (they differ from the record; --upgrade keeps them):",
                   [safe_text(relative, 600) for relative in found["edited"]])
    if found["missing"]:
        print_list("Managed files missing:", [safe_text(relative, 600) for relative in found["missing"]])
    for relative, state in found["wiki_schema"]:
        print(f"- {safe_text(relative, 600)}: {state}")
    if not_read:
        print_list(f"Record entries not read ({len(not_read)}):", [f"{label}: {reason}" for label, reason in not_read])
    return 0


# Godot check -------------------------------------------------------------------
#
# This command runs the project's own code, so it only starts when someone calls it; status and
# check never do. Godot exits with 0 after most script errors, so every step reads the log too.

GODOT_ERROR = re.compile(r"^\s*(?:USER |SHADER )?(?:SCRIPT ERROR|ERROR|Parse Error|Compile Error)\s*:|"
                         r"Shader compilation failed", re.IGNORECASE)
# Patterns for repeat_notes. A match is a place to look at, not a defect.
GD_TEXT = re.compile(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|#[^\n]*')
GLOBAL_RANDOM = re.compile(r"(?<![\w.])(?<!func )(?:randi|randf|randi_range|randf_range|randfn|randomize)\s*\("
                           r"|\.(?:shuffle|pick_random)\s*\(")
STRING_NAME_ARRAY = re.compile(r"\b(\w+)\s*:\s*Array\[StringName\]")
PLAIN_SORT = re.compile(r"\b(\w+)\.sort\s*\(")
RUNS_SCRIPT = re.compile(r"(?<![\w-])(?:-s|--script|--quit-after)(?![\w-])")
LAUNCHER_SUFFIXES = {".ps1", ".sh", ".bat", ".cmd", ".yml", ".yaml"}
REPEAT_SKIP = {".git", ".godot", ".game-planner", ".venv", "node_modules", "addons"}
GODOT_NOISE = re.compile(r"resources? still in use at exit", re.IGNORECASE)
NO_TESTS = re.compile(r"no test cases found|\b0 (?:tests?|passed)\b(?!.*\b[1-9]\d* passed)|\b0 tests? run\b", re.IGNORECASE)
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
COMPILE_MARK = "GAMEPLANNER_SCRIPTS"
COMPILE_SCRIPT = f"""extends SceneTree

func _initialize() -> void:
	var folders: Array[String] = ["res://"]
	var checked := 0
	var broken := 0
	while not folders.is_empty():
		var folder: String = folders.pop_back()
		var dir := DirAccess.open(folder)
		if dir == null or (folder != "res://" and dir.file_exists(".gdignore")):
			continue
		for child in dir.get_directories():
			if not child.begins_with("."):
				folders.append(folder.path_join(child))
		for file in dir.get_files():
			if file.get_extension() != "gd":
				continue
			checked += 1
			var script := load(folder.path_join(file)) as Script
			if script == null or not (script.can_instantiate() or script.is_abstract()):
				broken += 1
				print("BROKEN ", folder.path_join(file))
	print("{COMPILE_MARK} checked=%d broken=%d" % [checked, broken])
	quit(1 if broken > 0 else 0)
"""


def find_godot(given: str | None, project: Path) -> tuple[str | None, str]:
    """Return (absolute path, "") or (None, why). A program inside the project is never picked from PATH."""
    wanted = given or os.environ.get("GODOT")
    for name in [wanted] if wanted else ["godot", "godot4"]:
        found = shutil.which(name)
        if not found:
            continue
        path = Path(found).resolve()
        if not wanted and (path.is_relative_to(project) or path.is_relative_to(Path.cwd().resolve())):
            continue
        return str(path), ""
    if wanted:
        return None, f"Godot not found: {safe_text(wanted, 600)}"
    return None, "Godot not found; pass --godot <path> or set the GODOT variable"


def stop_process_tree(process: subprocess.Popen) -> None:
    """The Windows console build of Godot starts a second process, so end the whole tree."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait()


def run_godot(command: list[str], project: Path, timeout: int) -> tuple[int | None, list[str]]:
    """Run one step. Return (exit code or None after a timeout, output lines)."""
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen(command, cwd=project, stdin=subprocess.DEVNULL, stdout=log,
                                   stderr=subprocess.STDOUT, start_new_session=os.name != "nt")
        try:
            code: int | None = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            stop_process_tree(process)
            code = None
        except BaseException:
            stop_process_tree(process)
            raise
        log.seek(0)
        text = log.read().decode("utf-8", errors="replace")
    return code, [ANSI.sub("", line).rstrip() for line in text.splitlines()]


def godot_problems(code: int | None, lines: list[str], timeout: int) -> list[str]:
    """Why a step failed: timeout, exit code, or error lines that Godot does not turn into an exit code."""
    problems = [] if code == 0 else [f"no exit within {timeout} seconds" if code is None else f"exit code {code}"]
    return problems + [line.strip() for line in lines if GODOT_ERROR.search(line) and not GODOT_NOISE.search(line)]


def export_file_name(project: Path, preset: str) -> str | None:
    """File name of the preset's export_path, "" when it sets none, or None when there is no such preset."""
    data, _ = read_inside(project, "export_presets.cfg")
    for section in re.split(r"^\[preset\.\d+\]\s*$", (data or b"").decode("utf-8", errors="replace"), flags=re.MULTILINE)[1:]:
        name = re.search(r'^name="(.*)"\s*$', section, re.MULTILINE)
        if name and name.group(1) == preset:
            path = re.search(r'^export_path="(.*)"\s*$', section, re.MULTILINE)
            return re.split(r"[\\/]", path.group(1))[-1] if path else ""
    return None


def first_difference(first: list[str], second: list[str]) -> str:
    """Where two runs of one test printed something different, or "" when they printed the same."""
    for number, (one, two) in enumerate(itertools.zip_longest(first, second, fillvalue="(no line)"), 1):
        if one != two:
            return f"line {number}: {safe_text(one, 150)} | {safe_text(two, 150)}"
    return ""


def gdscript_code(text: str) -> str:
    """The script with strings and comments blanked. Line numbers stay the same."""
    return GD_TEXT.sub(lambda match: "\n" * match.group().count("\n"), text)


def repeat_notes(project: Path) -> list[str]:
    """Places that can make a second run play out differently. Text search only: hints, never a verdict."""
    notes: list[str] = []
    for folder, names, files in os.walk(project):
        names[:] = sorted(name for name in names if name not in REPEAT_SKIP and not is_link(Path(folder) / name))
        for file in sorted(files):
            suffix = Path(file).suffix.lower()
            if suffix != ".gd" and suffix not in LAUNCHER_SUFFIXES:
                continue
            relative = (Path(folder) / file).relative_to(project).as_posix()
            data, _ = read_inside(project, relative)
            text = normalize_newlines(data or b"").decode("utf-8", errors="replace")
            if suffix != ".gd":
                # Blank a line continuation (sh, PowerShell, cmd) but keep the line count.
                joined = re.sub(r"[\\`^]\n", "\0", text)
                line_number = 1
                for line in joined.split("\n"):
                    if ("--headless" in line and RUNS_SCRIPT.search(line) and "--fixed-fps" not in line
                            and not line.lstrip().lower().startswith(("#", "rem ", "::"))):
                        notes.append(f"{relative}:{line_number}: headless run without --fixed-fps")
                    line_number += 1 + line.count("\0")
                continue
            code = gdscript_code(text)
            named = set(STRING_NAME_ARRAY.findall(code))
            for line_number, line in enumerate(code.split("\n"), 1):
                if GLOBAL_RANDOM.search(line):
                    notes.append(f"{relative}:{line_number}: global random numbers (shared by the whole game)")
                if any(name in named for name in PLAIN_SORT.findall(line)):
                    notes.append(f"{relative}:{line_number}: sort() on StringName does not sort by text")
    return notes


def godot_check(project: Path, godot: str | None, tests: list[str], export: str | None, timeout: int,
                twice: bool = False) -> int:
    """Run the steps in order and stop at the first failure. 0 pass, 1 fail, 2 could not start."""
    project = project.resolve()
    if timeout < 1:
        print("Godot check NOT RUN: --timeout must be 1 or more")
        return 2
    if not (project / "project.godot").is_file():
        print(f"Godot check NOT RUN: no project.godot in {safe_text(str(project), 1000)}")
        return 2
    program, why = find_godot(godot, project)
    if program is None:
        print(f"Godot check NOT RUN: {why}")
        return 2
    if twice and not tests:
        print("Godot check NOT RUN: --twice needs --test")
        return 2
    export_name = export_file_name(project, export) if export else ""
    if export_name is None:
        print(f"Godot check NOT RUN: export_presets.cfg has no preset named {safe_text(export)}")
        return 2
    base = [program, "--headless", "--path", str(project)]
    settings = (read_inside(project, "project.godot")[0] or b"").decode("utf-8", errors="replace")
    has_scene = bool(re.search(r'^run/main_scene="[^"]+"', settings, re.MULTILINE))

    with tempfile.TemporaryDirectory(prefix="gameplanner-godot-", ignore_cleanup_errors=True) as temp:
        compile_script = Path(temp) / "compile_check.gd"
        compile_script.write_text(COMPILE_SCRIPT, encoding="utf-8", newline="\n")
        output = Path(temp) / "export" / (export_name or "game")
        output.parent.mkdir()
        steps = [("version", [program, "--headless", "--version"]),
                 ("import", [*base, "--import"]),
                 ("compile", [*base, "--script", str(compile_script)])]
        if has_scene:
            steps.append(("main scene, 300 frames", [*base, "--fixed-fps", "60", "--quit-after", "300"]))
        steps += [(f"test {test}", [*base, "--fixed-fps", "60", "--script", test]) for test in tests]
        if export:
            steps.append((f"export {export}", [*base, "--export-release", export, str(output)]))

        for label, command in steps:
            try:
                code, lines = run_godot(command, project, timeout)
                first_import = godot_problems(code, lines, timeout) if label == "import" and code == 0 else []
                if first_import:  # a fresh checkout loads resources before they are converted; judge the second run
                    code, lines = run_godot(command, project, timeout)
            except OSError as exc:
                print(f"Godot check NOT RUN: cannot start {safe_text(program, 600)}: {safe_text(str(exc))}")
                return 2
            problems = godot_problems(code, lines, timeout)
            said = [line.strip() for line in lines if line.strip()]
            note = ""
            if label == "version":
                note = said[-1] if said else ""
            elif label == "import" and first_import:
                note = f"clean on the second run; the first logged {len(first_import)} error line(s)"
            elif label == "compile":
                note = next((line for line in said if line.startswith(COMPILE_MARK)), "")
                problems += [line for line in said if line.startswith("BROKEN ")]
                if not note:
                    problems.append("the compile check did not finish")
                elif " checked=0 " in note:
                    note += " (no .gd files; C# is not covered)"
            elif label.startswith("test "):
                note = said[-1] if said else ""
                if not said or any(NO_TESTS.search(line) for line in said):
                    problems.append("the runner reported no executed test")
                if twice and not problems:
                    code, again = run_godot(command, project, timeout)
                    problems = godot_problems(code, again, timeout)
                    differs = first_difference(lines, again)
                    if differs:
                        problems.append(f"the second run printed something else (a printed clock time also counts): {differs}")
                    note += " (same output twice)"
            elif label.startswith("export "):
                files = [path for path in output.parent.rglob("*") if path.is_file() and path.stat().st_size]
                note = f"{len(files)} file(s), {sum(path.stat().st_size for path in files):,} bytes (temporary, deleted)"
                if not output.is_file() or not output.stat().st_size:
                    problems.append(f"the exported file is missing or empty: {output.name}")
            if problems:
                print(f"[FAIL] {safe_text(label)}")
                print_list("Problems:", [safe_text(problem, 400) for problem in problems], 20)
                print(f"Godot check FAIL at: {safe_text(label)} (later steps were not run)")
                return 1
            print(f"[ok] {safe_text(label)}{': ' + safe_text(note, 300) if note else ''}")

    missing = [text for text, skipped in (("main scene (none set)", not has_scene), ("tests (no --test)", not tests),
                                          ("export (no --export)", not export)) if skipped]
    if not twice and tests:
        missing.append("same result twice (no --twice)")
    notes = repeat_notes(project)
    if notes:
        print_list(f"Repeatability hints ({len(notes)}; not failures, fix those that change game results):", notes)
    print("Godot check PASS")
    print(f"Not checked: {', '.join([*missing, 'real rendering, input, and play by a person'])}")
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
    check = commands.add_parser("check", help="warn about missing, empty or contradicting project records (reads files only)")
    check.add_argument("--root", type=Path, default=None, help="game repository root (default: as for status)")
    check.add_argument("--strict", action="store_true", help="exit with code 1 when there is a warning")
    godot = commands.add_parser("godot-check", help="run a Godot project headless: import, compile, main scene, tests, export")
    godot.add_argument("project", type=Path, nargs="?", default=Path("."), help="folder with project.godot (default: .)")
    godot.add_argument("--godot", default=None, help="Godot executable (default: the GODOT variable, then PATH)")
    godot.add_argument("--test", action="append", default=[], metavar="SCRIPT",
                       help="test runner script such as res://tests/run.gd; repeat for more")
    godot.add_argument("--export", default=None, metavar="PRESET", help="also export this preset to a temporary folder")
    godot.add_argument("--twice", action="store_true", help="run each --test twice and fail when the output differs")
    godot.add_argument("--timeout", type=int, default=300, help="seconds allowed for each step (default: 300)")
    args = parser.parse_args(argv)

    if args.command == "godot-check":
        return godot_check(args.project, args.godot, args.test, args.export, args.timeout, args.twice)
    if args.command == "validate-work-order":
        return check_work_order_file(args.path)
    if args.command == "wiki-lint":
        return check_wiki(args.wiki_root)
    root = args.root.resolve() if args.root else find_project_root(Path.cwd().resolve())
    if root is None:
        print(f"No GamePlanner project (.game-planner/) at or above {safe_text(str(Path.cwd()), 1000)}; pass --root.")
        return 1
    if args.command == "check":
        return check_records(root, args.strict)
    return show_status(root)


if __name__ == "__main__":
    sys.exit(main())
