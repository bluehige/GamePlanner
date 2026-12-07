#!/usr/bin/env python3
"""Generate repository files from data.

    python scripts/generate.py tool-adapters   # docs/08_TOOL_ADAPTERS.md from adapters/tools.json
    python scripts/generate.py entry           # entry/game-planner/ from skills/, templates/ and plugin.json
    python scripts/generate.py all             # every target
    python scripts/generate.py all --check     # write nothing; fail if a generated file differs

A target is a function that takes the repository root and returns
{repository-relative POSIX path: file content}. Content is text (written with LF
line endings) or bytes (copied as is). Register it in TARGETS.
Targets that own a whole folder can also be listed in OWNED_DIRS so that
--check reports stale files the target no longer produces.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from pathlib import Path
from typing import Callable, Dict, Union

try:
    from .tool_adapters import TOOL_DATA_PATH, fact_ids, load_tool_data, tool_ids
except ImportError:
    sys.dont_write_bytecode = True
    _HERE = str(Path(__file__).resolve().parent)
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    from tool_adapters import TOOL_DATA_PATH, fact_ids, load_tool_data, tool_ids  # type: ignore[no-redef]

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL_ADAPTERS_DOC = "docs/08_TOOL_ADAPTERS.md"

Content = Union[str, bytes]
Target = Callable[[Path], Dict[str, Content]]


def _cell(text: str) -> str:
    """Make text safe inside a Markdown table cell."""
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def _code_list(items: list[str]) -> str:
    return ", ".join(f"`{item}`" for item in items)


def render_tool_adapters(repo_root: Path) -> dict[str, str]:
    data = load_tool_data(repo_root)
    tools = tool_ids(data)
    labels = {fact["id"]: fact["label"] for fact in data["facts"]}
    names = {tool: data["tools"][tool]["name"] for tool in tools}

    lines: list[str] = [
        "# 08. 도구 대응표",
        "",
        f"> 이 파일은 `{TOOL_DATA_PATH}`에서 만든다. 직접 고치지 않는다.",
        f"> 사실을 고칠 때는 `{TOOL_DATA_PATH}`을 고친 뒤 `python scripts/generate.py tool-adapters`로 다시 만든다.",
        "> 만든 결과와 이 파일이 같은지는 `python scripts/generate.py all --check`로 확인한다.",
        "",
        "도구마다 다른 사실(안내 파일, 스킬 폴더, 헤드리스 실행 등)을 한곳에 모은 표다.",
        "모르는 칸은 \"미확인\"으로 둔다. 칸마다의 확인 날짜, 버전, 출처는 아래 \"확인 기록\"에 있다.",
        "출처가 \"실측\"인 칸은 적힌 버전을 실제로 돌려 본 결과다. 문서와 실측이 다르면 실측을 따른다.",
        "",
        "## 대응표",
        "",
        "| 사실 | " + " | ".join(_cell(names[tool]) for tool in tools) + " |",
        "|---|" + "---|" * len(tools),
    ]
    for fact_id in fact_ids(data):
        row = [_cell(labels[fact_id])]
        for tool in tools:
            row.append(_cell(data["tools"][tool]["facts"][fact_id]["value"]))
        lines.append("| " + " | ".join(row) + " |")

    lines += [
        "",
        "## 공통 규칙",
        "",
        f"- 도구 순서: {_code_list(tools)}. 사용자 범위의 스킬 폴더를 찾을 때 이 순서를 쓴다.",
        f"- 도구 전용 경로: {_code_list(data['tool_only_paths'])}",
        f"- 여러 도구가 함께 쓰는 이름(허용): {_code_list(data['shared_names'])}",
        "",
        "| 도구 ID | 이름 | 도구 이름으로 찾는 낱말 | 프로젝트에 만드는 안내 블록 |",
        "|---|---|---|---|",
    ]
    for tool in tools:
        info = data["tools"][tool]
        block = info["guidance_block"]
        block_text = "없음" if block is None else f"`{block['file']}` (템플릿 `{block['template']}`)"
        lines.append(
            f"| `{tool}` | {_cell(info['name'])} | {_cell(_code_list(info['terms']))} | {_cell(block_text)} |"
        )

    lines += ["", "## 확인 기록", ""]
    for tool in tools:
        lines += [
            f"### {names[tool]} (`{tool}`)",
            "",
            "| 사실 | 확인 날짜 | 버전 | 출처 |",
            "|---|---|---|---|",
        ]
        for fact_id in fact_ids(data):
            cell = data["tools"][tool]["facts"][fact_id]
            source = cell["source"]
            source_text = f"<{source}>" if source.startswith(("http://", "https://")) else source
            lines.append(
                f"| {_cell(labels[fact_id])} | {cell['checked']} | {_cell(cell['version'])} | {_cell(source_text)} |"
            )
        lines.append("")

    return {TOOL_ADAPTERS_DOC: "\n".join(lines).rstrip("\n") + "\n"}


# Entry skill ---------------------------------------------------------------------
#
# entry/game-planner/ is the one skill installed for every tool. SKILL.md is written by hand except
# for the part between GENERATED_START and GENERATED_END. Everything else listed below is generated:
#   VERSION          the version in .codex-plugin/plugin.json
#   stages/NN.md     body of skills/NN-*/SKILL.md without its frontmatter
#   stages/NN/...    files next to that SKILL.md (references), with Markdown links fixed
#   templates/...    copy of templates/
#   scripts/gp.py    byte-for-byte copy of scripts/gp.py; scripts/status.py loads it instead of running
#                    the gp.py found in a project (scripts/ itself is not owned: status.py is hand-written)

ENTRY_DIR = "entry/game-planner"
GP_SOURCE = "scripts/gp.py"
ENTRY_GP = f"{ENTRY_DIR}/scripts/gp.py"
ENTRY_SKILL = f"{ENTRY_DIR}/SKILL.md"
ENTRY_VERSION = f"{ENTRY_DIR}/VERSION"
ENTRY_STAGES = f"{ENTRY_DIR}/stages"
ENTRY_TEMPLATES = f"{ENTRY_DIR}/templates"
ROUTER_SECTIONS = ("## 경로표", "## 하드 게이트")
GENERATED_START = "<!-- generated:start (scripts/generate.py entry) -->"
GENERATED_END = "<!-- generated:end -->"
STAGE_DIR_PATTERN = re.compile(r"^(\d{2})-(.+)$")
MARKDOWN_LINK = re.compile(r"(!?\[[^\]]*\]\()([^)\s]+)((?:\s+\"[^\"]*\")?\))")


def _read_source(path: Path) -> Content:
    """Read a file to copy: UTF-8 text with LF line endings, or the raw bytes when it is not UTF-8."""
    data = path.read_bytes()
    try:
        return _normalize(data.decode("utf-8"))
    except UnicodeDecodeError:
        return data


def stage_dirs(repo_root: Path) -> list[tuple[str, Path]]:
    """(stage number, folder) for every numbered skill folder, in order."""
    skills = repo_root / "skills"
    if not skills.is_dir():
        raise ValueError("skills/ is missing")
    found: list[tuple[str, Path]] = []
    for folder in sorted(path for path in skills.iterdir() if path.is_dir()):
        match = STAGE_DIR_PATTERN.match(folder.name)
        if match and (folder / "SKILL.md").is_file():
            found.append((match.group(1), folder))
    if not found:
        raise ValueError("skills/ has no numbered skill folders")
    return found


def strip_frontmatter(text: str) -> str:
    """Return the body after a leading --- frontmatter block, without leading blank lines."""
    lines = _normalize(text).split("\n")
    if lines and lines[0].strip() == "---":
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                lines = lines[index + 1:]
                break
        else:
            raise ValueError("frontmatter is not closed with ---")
    return "\n".join(lines).lstrip("\n")


def _entry_path(repo_rel: str, stage_of_dir: dict[str, str]) -> str | None:
    """Where a repository file lives inside the entry skill folder (relative to it), or None."""
    parts = repo_rel.split("/")
    if parts[0] == "templates" and len(parts) > 1:
        return repo_rel
    if parts[0] == "skills" and len(parts) > 2 and parts[1] in stage_of_dir:
        stage = stage_of_dir[parts[1]]
        rest = "/".join(parts[2:])
        return f"stages/{stage}.md" if rest == "SKILL.md" else f"stages/{stage}/{rest}"
    return None


def rewrite_links(text: str, source_rel: str, dest_rel: str, stage_of_dir: dict[str, str]) -> tuple[str, list[str]]:
    """Fix relative Markdown links of a file moved from source_rel (repository) to dest_rel (entry folder).

    Links to files that also exist in the entry folder are pointed at the copy. Other relative links
    are left as written and returned so they can be reported.
    """
    outside: list[str] = []

    def fix(match: re.Match[str]) -> str:
        target = match.group(2)
        if target.startswith(("http://", "https://", "mailto:", "#", "/")) or ":" in target.split("/")[0]:
            return match.group(0)
        path_part, sep, anchor = target.partition("#")
        if not path_part:
            return match.group(0)
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(source_rel), path_part))
        moved = None if resolved.startswith("..") else _entry_path(resolved, stage_of_dir)
        if moved is None:
            outside.append(target)
            return match.group(0)
        new_target = posixpath.relpath(moved, posixpath.dirname(dest_rel) or ".") + sep + anchor
        return match.group(1) + new_target + match.group(3)

    return MARKDOWN_LINK.sub(fix, text), outside


def router_sections(repo_root: Path) -> str:
    """The route table and hard gate sections of the router, word for word with their headings."""
    stages = stage_dirs(repo_root)
    router = next((folder for stage, folder in stages if stage == "00"), None)
    if router is None:
        raise ValueError("skills/00-*/SKILL.md is missing")
    lines = _normalize((router / "SKILL.md").read_text(encoding="utf-8")).split("\n")
    sections: list[str] = []
    for heading in ROUTER_SECTIONS:
        starts = [index for index, line in enumerate(lines) if line.rstrip() == heading]
        if len(starts) != 1:
            raise ValueError(f"{router.name}/SKILL.md must have exactly one '{heading}' section (found {len(starts)})")
        body: list[str] = []
        fenced = False
        for line in lines[starts[0]:]:
            if line.lstrip().startswith("```"):
                fenced = not fenced
            if body and not fenced and line.startswith("## "):
                break
            body.append(line)
        sections.append("\n".join(body).strip("\n"))
    return "\n\n".join(sections)


def stage_table(repo_root: Path) -> str:
    lines = [
        "## 단계 대응표",
        "",
        "경로표와 단계 문서가 `NN-이름`으로 부르는 단계는 이 표에서 파일을 찾는다. 파일은 이 스킬 폴더 기준이다.",
        "",
        "| 번호 | 이름 | 파일 |",
        "|---|---|---|",
    ]
    for stage, folder in stage_dirs(repo_root):
        lines.append(f"| {stage} | `{folder.name}` | `stages/{stage}.md` |")
    return "\n".join(lines)


def render_entry_skill(repo_root: Path) -> str:
    path = repo_root / ENTRY_SKILL
    if not path.is_file():
        raise ValueError(f"{ENTRY_SKILL} is missing; it is written by hand around the generated part")
    text = _normalize(path.read_text(encoding="utf-8"))
    for marker in (GENERATED_START, GENERATED_END):
        count = text.count(marker)
        if count != 1:
            raise ValueError(f"{ENTRY_SKILL} must contain the marker '{marker}' exactly once (found {count})")
    head, rest = text.split(GENERATED_START, 1)
    _, tail = rest.split(GENERATED_END, 1)
    if GENERATED_END in head:
        raise ValueError(f"{ENTRY_SKILL}: '{GENERATED_END}' comes before '{GENERATED_START}'")
    generated = "\n\n".join([
        "<!-- 이 표시 사이는 `python scripts/generate.py entry`가 `skills/00-*/SKILL.md`와 `skills/`에서 만든다. "
        "직접 고치지 않는다. -->",
        router_sections(repo_root),
        stage_table(repo_root),
    ])
    return f"{head}{GENERATED_START}\n{generated}\n{GENERATED_END}{tail}"


def plugin_version(repo_root: Path) -> str:
    path = repo_root / ".codex-plugin/plugin.json"
    try:
        version = json.loads(path.read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError, AttributeError) as exc:
        raise ValueError(f"cannot read the version from .codex-plugin/plugin.json: {exc}") from exc
    if not isinstance(version, str) or not version.strip():
        raise ValueError(".codex-plugin/plugin.json has no version")
    return version.strip()


def entry_links_outside(repo_root: Path) -> dict[str, list[str]]:
    """Relative links in stage files that point outside the entry folder: {entry file: [targets]}."""
    found: dict[str, list[str]] = {}
    for rel, (_, outside) in _stage_files(repo_root).items():
        if outside:
            found[rel] = outside
    return found


def _stage_files(repo_root: Path) -> dict[str, tuple[Content, list[str]]]:
    stages = stage_dirs(repo_root)
    stage_of_dir = {folder.name: stage for stage, folder in stages}
    files: dict[str, tuple[Content, list[str]]] = {}
    for stage, folder in stages:
        for path in sorted(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
            inner = path.relative_to(folder).as_posix()
            source_rel = f"skills/{folder.name}/{inner}"
            dest_rel = _entry_path(source_rel, stage_of_dir)
            assert dest_rel is not None
            content = _read_source(path)
            outside: list[str] = []
            if inner == "SKILL.md":
                assert isinstance(content, str)
                body, outside = rewrite_links(strip_frontmatter(content), source_rel, dest_rel, stage_of_dir)
                content = (
                    f"<!-- 생성 파일이다. 원본은 `skills/{folder.name}/SKILL.md`이고 직접 고치지 않는다. -->\n\n{body}"
                )
            elif isinstance(content, str) and path.suffix.lower() == ".md":
                content, outside = rewrite_links(content, source_rel, dest_rel, stage_of_dir)
            files[f"{ENTRY_DIR}/{dest_rel}"] = (content, outside)
    return files


def render_entry(repo_root: Path) -> dict[str, Content]:
    outputs: dict[str, Content] = {
        ENTRY_VERSION: plugin_version(repo_root) + "\n",
        ENTRY_SKILL: render_entry_skill(repo_root),
    }
    for rel, (content, _) in _stage_files(repo_root).items():
        outputs[rel] = content
    gp_source = repo_root / GP_SOURCE
    if not gp_source.is_file():
        raise ValueError(f"{GP_SOURCE} is missing")
    outputs[ENTRY_GP] = gp_source.read_bytes()
    templates = repo_root / "templates"
    if not templates.is_dir():
        raise ValueError("templates/ is missing")
    for path in sorted(p for p in templates.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        outputs[f"{ENTRY_TEMPLATES}/{path.relative_to(templates).as_posix()}"] = _read_source(path)
    return outputs


TARGETS: dict[str, Target] = {
    "tool-adapters": render_tool_adapters,
    "entry": render_entry,
}

# Target name -> repository-relative folders the target owns completely.
# With --check, files inside an owned folder that the target does not produce are reported as stale.
OWNED_DIRS: dict[str, list[str]] = {
    "entry": [ENTRY_STAGES, ENTRY_TEMPLATES],
}


def _normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _same(path: Path, content: Content) -> bool:
    """True when the file on disk already holds the content (line endings ignored for text)."""
    data = path.read_bytes()
    if isinstance(content, bytes):
        return data == content
    try:
        return _normalize(data.decode("utf-8")) == _normalize(content)
    except UnicodeDecodeError:
        return False


def build(names: list[str], repo_root: Path) -> dict[str, Content]:
    outputs: dict[str, Content] = {}
    for name in names:
        for rel, content in TARGETS[name](repo_root).items():
            if rel in outputs:
                raise ValueError(f"two targets produce the same file: {rel}")
            outputs[rel] = content
    return dict(sorted(outputs.items()))


def stale_files(names: list[str], outputs: dict[str, Content], repo_root: Path) -> list[str]:
    stale: list[str] = []
    for name in names:
        for folder in OWNED_DIRS.get(name, []):
            base = repo_root / folder
            if not base.is_dir():
                continue
            for path in sorted(base.rglob("*")):
                if path.is_file():
                    rel = path.relative_to(repo_root).as_posix()
                    if rel not in outputs:
                        stale.append(rel)
    return stale


def check(names: list[str], repo_root: Path) -> list[str]:
    """Return problems: generated files that differ or are missing, and stale files in owned folders."""
    outputs = build(names, repo_root)
    problems: list[str] = []
    for rel, content in outputs.items():
        path = repo_root / rel
        if not path.is_file():
            problems.append(f"missing: {rel}")
        elif not _same(path, content):
            problems.append(f"differs: {rel}")
    problems += [f"stale: {rel}" for rel in stale_files(names, outputs, repo_root)]
    return problems


def write(names: list[str], repo_root: Path) -> list[str]:
    outputs = build(names, repo_root)
    written: list[str] = []
    for rel, content in outputs.items():
        path = repo_root / rel
        if path.is_file() and _same(path, content):
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
        written.append(rel)
    for rel in stale_files(names, outputs, repo_root):
        (repo_root / rel).unlink()
        written.append(f"removed {rel}")
        _remove_empty_parents(repo_root / rel, names, repo_root)
    return written


def _remove_empty_parents(path: Path, names: list[str], repo_root: Path) -> None:
    """Remove folders left empty by a stale file, but never an owned folder itself."""
    owned = {(repo_root / folder).resolve() for name in names for folder in OWNED_DIRS.get(name, [])}
    parent = path.parent
    while parent.resolve() not in owned and parent.resolve() != repo_root.resolve():
        try:
            parent.rmdir()
        except OSError:
            return
        parent = parent.parent


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8")
            except (ValueError, OSError):
                pass
    parser = argparse.ArgumentParser(description="Generate repository files from data.")
    parser.add_argument("target", nargs="?", default="all", choices=["all", *TARGETS])
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 if generated files differ")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    names = list(TARGETS) if args.target == "all" else [args.target]
    root = args.root.resolve()
    try:
        if args.check:
            problems = check(names, root)
            if problems:
                for problem in problems:
                    print(problem, file=sys.stderr)
                print("Generated files are out of date. Run: python scripts/generate.py all", file=sys.stderr)
                return 1
            print(f"Generated files are up to date ({', '.join(names)}).")
            return 0
        written = write(names, root)
        for rel in written:
            print(f"wrote {rel}")
        if not written:
            print("Nothing to update.")
        return 0
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
