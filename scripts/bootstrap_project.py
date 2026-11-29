#!/usr/bin/env python3
"""Bootstrap GamePlanner contracts, project skill, tools, and LLM Wiki in a game repository."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = REPO_ROOT / "templates"
AGENTS_BLOCK_START = "<!-- game-planner:start -->"
AGENTS_BLOCK_END = "<!-- game-planner:end -->"
TOOL_SCRIPTS = ["validate_work_order.py", "wiki_lint.py"]
TOOL_SCHEMAS = ["work-order.schema.json", "incident.schema.json"]


def render_template(name: str, replacements: dict[str, str]) -> str:
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    for key, value in replacements.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def write_file(path: Path, content: str, force: bool, created: list[Path], skipped: list[Path]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        skipped.append(path)
        return
    path.write_text(content.rstrip() + "\n", encoding="utf-8")
    created.append(path)


def valid_slug(value: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value))


def game_planner_version() -> str:
    try:
        plugin = json.loads((REPO_ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "unknown"
    return str(plugin.get("version", "unknown"))


def upsert_agents_block(
    path: Path, block: str, force: bool, created: list[Path], skipped: list[Path]
) -> None:
    """Add the GamePlanner block to AGENTS.md without touching the rest of the file."""
    block = block.strip()
    if not path.exists():
        path.write_text(block + "\n", encoding="utf-8")
        created.append(path)
        return
    # Read and write without newline translation so the existing rules keep their line endings.
    with path.open(encoding="utf-8", newline="") as handle:
        text = handle.read()
    newline = "\r\n" if "\r\n" in text else "\n"
    block = block.replace("\n", newline)
    start = text.find(AGENTS_BLOCK_START)
    end = text.find(AGENTS_BLOCK_END)
    if start != -1 and end > start:
        if not force:
            skipped.append(path)
            return
        text = text[:start] + block + text[end + len(AGENTS_BLOCK_END):]
    else:
        text = text.rstrip() + newline * 2 + block
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text.rstrip() + newline)
    created.append(path)


def install_plan(
    target: Path, plan: Path, force: bool, created: list[Path], skipped: list[Path]
) -> str:
    """Make the design document available inside the game repository and return its relative path."""
    plan = plan.resolve()
    try:
        return plan.relative_to(target).as_posix()
    except ValueError:
        pass
    destination = target / "docs/foundation/source" / plan.name
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and not force:
        skipped.append(destination)
    else:
        shutil.copy2(plan, destination)
        created.append(destination)
    return destination.relative_to(target).as_posix()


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
) -> tuple[list[Path], list[Path]]:
    target = target.resolve()
    target.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    skipped: list[Path] = []
    platform_text = ", ".join(platforms) if platforms else "UNSET"
    source_plan = install_plan(target, plan, force, created, skipped) if plan else None
    replacements = {
        "project_slug": slug,
        "game_title": game_title,
        "engine": engine,
        "platforms": platform_text,
        "genre": genre,
        "source_plan": source_plan or "UNSET",
    }

    mapping = {
        "docs/foundation/GAME_CONTRACT.md": "GAME_CONTRACT.template.md",
        "docs/foundation/CONTEXT.md": "CONTEXT.template.md",
        "docs/foundation/DECISION_LOG.md": "DECISION_LOG.template.md",
        "docs/foundation/RISK_REGISTER.md": "RISK_REGISTER.template.md",
        "docs/foundation/PROTOTYPE_BRIEF.md": "PROTOTYPE_BRIEF.template.md",
        "docs/foundation/GAME_DESIGN_SPEC.md": "GAME_DESIGN_SPEC.template.md",
        f".agents/skills/{slug}-foundation/SKILL.md": "PROJECT_FOUNDATION_SKILL.template.md",
        ".game-wiki/SCHEMA.md": "WIKI_SCHEMA.template.md",
    }
    if source_plan:
        mapping["docs/foundation/PLAN_INTAKE.md"] = "PLAN_INTAKE.template.md"
    for destination, template_name in mapping.items():
        write_file(target / destination, render_template(template_name, replacements), force, created, skipped)

    # Skills refer to these copies so they keep working outside the GamePlanner repository.
    for name in TOOL_SCRIPTS:
        content = (REPO_ROOT / "scripts" / name).read_text(encoding="utf-8")
        write_file(target / ".game-planner/tools" / name, content, force, created, skipped)
    for name in TOOL_SCHEMAS:
        content = (REPO_ROOT / "schemas" / name).read_text(encoding="utf-8")
        write_file(target / ".game-planner/schemas" / name, content, force, created, skipped)
    for template in sorted(TEMPLATES.glob("*.template.*")):
        content = template.read_text(encoding="utf-8")
        write_file(target / ".game-planner/templates" / template.name, content, force, created, skipped)
    if install_skills:
        for skill in sorted((REPO_ROOT / "skills").glob("*/SKILL.md")):
            content = skill.read_text(encoding="utf-8")
            write_file(
                target / ".agents/skills" / skill.parent.name / "SKILL.md", content, force, created, skipped
            )

    config = {
        "schema_version": "1.1",
        "game_planner_version": game_planner_version(),
        "project_slug": slug,
        "game_title": game_title,
        "engine": engine,
        "platforms": platforms,
        "genre": genre,
        "created_at": date.today().isoformat(),
        "skill_sequence": [f"{i:02d}" for i in range(19)] + ["90"],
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
        },
        "skills_installed": install_skills,
    }
    write_file(
        target / ".game-planner/config.json",
        json.dumps(config, ensure_ascii=False, indent=2),
        force,
        created,
        skipped,
    )

    upsert_agents_block(
        target / "AGENTS.md",
        render_template("AGENTS_BLOCK.template.md", replacements),
        force,
        created,
        skipped,
    )

    next_action = (
        f"Run 02 INTAKE on {source_plan}." if source_plan else "Complete the Game Contract."
    )
    initial_files = {
        ".game-wiki/index.md": f"# {game_title} Wiki Index\n\n- [Current State](current-state.md)\n- [Timeline](log.md)\n",
        ".game-wiki/log.md": f"# {game_title} Development Log\n\n- {date.today().isoformat()}: GamePlanner bootstrap created.\n",
        ".game-wiki/current-state.md": (
            f"# Current State\n\n- Goal: UNSET\n- Branch: UNSET\n- HEAD SHA: UNSET\n"
            f"- Build ID: UNSET\n- Next safe action: {next_action}\n- Do not touch: UNSET\n"
        ),
    }
    for destination, content in initial_files.items():
        write_file(target / destination, content, force, created, skipped)

    wiki_dirs = [
        "raw/sessions", "raw/tool-logs", "raw/screenshots", "raw/playtest-notes",
        "project/systems", "decisions", "incidents", "rules", "experiments",
        "playtests", "verifications", "releases", "handoffs", "_archive",
    ]
    for directory in wiki_dirs:
        write_file(target / ".game-wiki" / directory / ".gitkeep", "", force, created, skipped)

    production_dirs = [
        "work-orders", "impacts", "art", "assets", "balance", "implementation",
        "incidents", "data-validation", "verification", "playtests", "releases",
    ]
    for directory in production_dirs:
        write_file(target / "docs/game-planner" / directory / ".gitkeep", "", force, created, skipped)

    return created, skipped


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--title", default=None)
    parser.add_argument("--engine", default="UNSET")
    parser.add_argument("--platform", action="append", default=[])
    parser.add_argument("--genre", default="UNSET")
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
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    if not valid_slug(args.slug):
        print("--slug must use lowercase kebab-case, for example my-game")
        return 2
    if args.plan is not None and not args.plan.is_file():
        print(f"--plan file does not exist: {args.plan}")
        return 2
    title = args.title or args.slug.replace("-", " ").title()
    created, skipped = bootstrap(
        args.target,
        args.slug,
        title,
        args.engine,
        args.platform,
        args.genre,
        args.force,
        args.plan,
        args.install_skills,
    )
    print(f"GamePlanner bootstrap complete: {len(created)} written, {len(skipped)} skipped")
    for path in created:
        print(f"+ {path.relative_to(args.target.resolve())}")
    if skipped:
        print("Existing files were not overwritten. Use --force only after reviewing them.")
    if args.plan is not None:
        print("Next: ask the agent to run 02-game-foundation-director in INTAKE mode.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
