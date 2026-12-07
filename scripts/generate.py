#!/usr/bin/env python3
"""Generate repository files from data.

    python scripts/generate.py tool-adapters   # docs/08_TOOL_ADAPTERS.md from adapters/tools.json
    python scripts/generate.py all             # every target
    python scripts/generate.py all --check     # write nothing; fail if a generated file differs

A target is a function that takes the repository root and returns
{repository-relative POSIX path: file content}. Register it in TARGETS.
Targets that own a whole folder can also be listed in OWNED_DIRS so that
--check reports stale files the target no longer produces.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Callable, Dict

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

Target = Callable[[Path], Dict[str, str]]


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


TARGETS: dict[str, Target] = {
    "tool-adapters": render_tool_adapters,
}

# Target name -> repository-relative folders the target owns completely.
# With --check, files inside an owned folder that the target does not produce are reported as stale.
OWNED_DIRS: dict[str, list[str]] = {}


def _normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def build(names: list[str], repo_root: Path) -> dict[str, str]:
    outputs: dict[str, str] = {}
    for name in names:
        for rel, content in TARGETS[name](repo_root).items():
            if rel in outputs:
                raise ValueError(f"two targets produce the same file: {rel}")
            outputs[rel] = content
    return dict(sorted(outputs.items()))


def stale_files(names: list[str], outputs: dict[str, str], repo_root: Path) -> list[str]:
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
        elif _normalize(path.read_text(encoding="utf-8")) != _normalize(content):
            problems.append(f"differs: {rel}")
    problems += [f"stale: {rel}" for rel in stale_files(names, outputs, repo_root)]
    return problems


def write(names: list[str], repo_root: Path) -> list[str]:
    outputs = build(names, repo_root)
    written: list[str] = []
    for rel, content in outputs.items():
        path = repo_root / rel
        if path.is_file() and _normalize(path.read_text(encoding="utf-8")) == content:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        written.append(rel)
    for rel in stale_files(names, outputs, repo_root):
        (repo_root / rel).unlink()
        written.append(f"removed {rel}")
    return written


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
