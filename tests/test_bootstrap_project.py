from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts.bootstrap_project import (
    AGENTS_BLOCK_END,
    AGENTS_BLOCK_START,
    bootstrap,
    build_config,
    merge_config,
    run_bootstrap,
    run_upgrade,
)
from scripts.gp import content_hash, file_hash
from scripts.wiki_lint import lint_wiki

REPO_ROOT = Path(__file__).resolve().parents[1]


def set_version(release: Path, version: str) -> None:
    plugin = release / ".codex-plugin/plugin.json"
    plugin.parent.mkdir(parents=True, exist_ok=True)
    plugin.write_text(json.dumps({"name": "game-planner", "version": version}) + "\n", encoding="utf-8")


def make_release(release: Path, version: str) -> Path:
    """Copy what the bootstrap reads from GamePlanner into a separate release folder."""
    for name in ("scripts", "schemas", "templates", "adapters"):
        shutil.copytree(REPO_ROOT / name, release / name, ignore=shutil.ignore_patterns("__pycache__"))
    set_version(release, version)
    return release


def append_line(path: Path, line: str) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")


def gameplanner_owned(relative: str) -> bool:
    return relative.startswith(".game-planner/") or relative == ".game-wiki/SCHEMA.md"


def snapshot(root: Path, skip=lambda relative: False) -> dict[str, bytes]:
    files = (path for path in root.rglob("*") if path.is_file())
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in files
        if not skip(path.relative_to(root).as_posix())
    }


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class BootstrapProjectTests(unittest.TestCase):
    def test_bootstrap_creates_contracts_skill_and_wiki(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "my-game"
            created, skipped = bootstrap(
                target=target,
                slug="my-game",
                game_title="My Game",
                engine="Godot 4.5",
                platforms=["Windows", "Linux"],
                genre="Strategy",
            )
            self.assertGreater(len(created), 20)
            self.assertEqual([], skipped)
            self.assertTrue((target / "docs/foundation/GAME_CONTRACT.md").exists())
            self.assertTrue((target / ".agents/skills/my-game-foundation/SKILL.md").exists())
            config = json.loads((target / ".game-planner/config.json").read_text(encoding="utf-8"))
            self.assertEqual("Godot 4.5", config["engine"])
            self.assertEqual([], lint_wiki(target / ".game-wiki"))

    def test_bootstrap_does_not_overwrite_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "my-game"
            bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG")
            contract = target / "docs/foundation/GAME_CONTRACT.md"
            contract.write_text("custom\n", encoding="utf-8")
            _, skipped = bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG")
            self.assertIn(contract.resolve(), skipped)  # the outcome holds resolved paths (no short 8.3 names)
            self.assertEqual("custom\n", contract.read_text(encoding="utf-8"))

    def test_config_records_state_and_every_listed_path_exists(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "my-game"
            bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG")
            config = json.loads((target / ".game-planner/config.json").read_text(encoding="utf-8"))
            self.assertEqual(
                {"current_stage": "02", "contract_status": "draft", "source_plan": None},
                config["state"],
            )
            self.assertEqual({"build", "test", "run"}, set(config["verification_commands"]))
            self.assertIsNone(config["documents"]["plan_intake"])
            self.assertFalse((target / "docs/foundation/PLAN_INTAKE.md").exists())
            listed = [value for value in config["documents"].values() if value]
            listed += list(config["tools"].values())
            for relative in listed:
                self.assertTrue((target / relative).exists(), relative)

    def test_copied_tools_run_inside_the_game_repository(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "my-game"
            bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG")
            work_order = target / "docs/game-planner/work-orders/WO-2026-0001.json"
            work_order.write_text(
                (REPO_ROOT / "examples/tactical-dungeon/work-order.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            commands = [
                [".game-planner/tools/validate_work_order.py", "docs/game-planner/work-orders/WO-2026-0001.json"],
                [".game-planner/tools/wiki_lint.py", ".game-wiki"],
            ]
            for command in commands:
                result = subprocess.run(
                    [sys.executable, *command], cwd=target, capture_output=True, text=True, encoding="utf-8"
                )
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertTrue((target / ".game-planner/templates/INCIDENT.template.md").exists())
            self.assertTrue((target / ".game-planner/templates/HANDOFF.template.md").exists())
            self.assertTrue((target / ".game-planner/schemas/work-order.schema.json").exists())

    def test_agents_block_is_appended_once_and_keeps_existing_rules(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "my-game"
            target.mkdir()
            agents = target / "AGENTS.md"
            agents.write_text("# My Rules\n\n- keep me\n", encoding="utf-8")
            bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG")
            _, skipped = bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG")
            text = agents.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("# My Rules\n\n- keep me\n"))
            self.assertEqual(1, text.count(AGENTS_BLOCK_START))
            self.assertEqual(1, text.count(AGENTS_BLOCK_END))
            self.assertIn("game-production-router", text)
            self.assertIn(".agents/skills/my-game-foundation/SKILL.md", text)
            self.assertIn(agents.resolve(), skipped)

            bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG", force=True)
            forced = agents.read_text(encoding="utf-8")
            self.assertTrue(forced.startswith("# My Rules\n\n- keep me\n"))
            self.assertEqual(1, forced.count(AGENTS_BLOCK_START))

    def test_agents_block_keeps_existing_bytes_and_line_endings(self) -> None:
        for newline in (b"\n", b"\r\n"):
            with tempfile.TemporaryDirectory() as temp:
                target = Path(temp) / "my-game"
                target.mkdir()
                original = b"# My Rules" + newline * 2 + b"- keep me" + newline
                agents = target / "AGENTS.md"
                agents.write_bytes(original)
                bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG")
                result = agents.read_bytes()
                self.assertTrue(result.startswith(original))
                self.assertIn(AGENTS_BLOCK_START.encode(), result)
                if newline == b"\n":
                    self.assertNotIn(b"\r\n", result)
                else:
                    self.assertEqual(result.count(b"\n"), result.count(b"\r\n"))

    def test_agents_file_is_created_when_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "my-game"
            bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG")
            text = (target / "AGENTS.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith(AGENTS_BLOCK_START))

    def test_plan_outside_target_is_copied_and_recorded(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            plan = Path(temp) / "기획서.md"
            plan.write_text("# 기획서\n\n핵심 루프: 배치 후 전투\n", encoding="utf-8")
            target = Path(temp) / "my-game"
            bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG", plan=plan)
            copied = target / "docs/foundation/source/기획서.md"
            self.assertEqual(plan.read_text(encoding="utf-8"), copied.read_text(encoding="utf-8"))
            config = json.loads((target / ".game-planner/config.json").read_text(encoding="utf-8"))
            self.assertEqual("docs/foundation/source/기획서.md", config["state"]["source_plan"])
            self.assertEqual("docs/foundation/PLAN_INTAKE.md", config["documents"]["plan_intake"])
            intake = (target / "docs/foundation/PLAN_INTAKE.md").read_text(encoding="utf-8")
            self.assertIn("docs/foundation/source/기획서.md", intake)
            self.assertNotIn("{{", intake)
            state = (target / ".game-wiki/current-state.md").read_text(encoding="utf-8")
            self.assertIn("INTAKE", state)

    def test_install_skills_copies_every_numbered_skill(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "my-game"
            bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG", install_skills=True)
            expected = sorted(path.parent.name for path in (REPO_ROOT / "skills").glob("*/SKILL.md"))
            installed = sorted(
                path.parent.name
                for path in (target / ".agents/skills").glob("*/SKILL.md")
                if path.parent.name != "my-game-foundation"
            )
            self.assertEqual(expected, installed)
            self.assertEqual(20, len(installed))
            config = json.loads((target / ".game-planner/config.json").read_text(encoding="utf-8"))
            self.assertTrue(config["skills_installed"])

    def test_skills_are_not_installed_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "my-game"
            bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG")
            self.assertEqual(
                ["my-game-foundation"], [path.name for path in (target / ".agents/skills").iterdir()]
            )
            config = json.loads((target / ".game-planner/config.json").read_text(encoding="utf-8"))
            self.assertFalse(config["skills_installed"])

    def test_plan_inside_target_is_recorded_without_copy(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "my-game"
            (target / "design").mkdir(parents=True)
            plan = target / "design/gdd.md"
            plan.write_text("# GDD\n", encoding="utf-8")
            bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG", plan=plan)
            config = json.loads((target / ".game-planner/config.json").read_text(encoding="utf-8"))
            self.assertEqual("design/gdd.md", config["state"]["source_plan"])
            self.assertFalse((target / "docs/foundation/source").exists())


class UpgradeAndBackupTests(unittest.TestCase):
    def install(self, temp: Path, release: Path = REPO_ROOT, **options) -> Path:
        target = temp / "게임 저장소"
        run_bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG", repo_root=release, **options)
        return target

    def test_force_keeps_its_range_and_backs_up_changed_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            target = self.install(temp)
            contract = target / "docs/foundation/GAME_CONTRACT.md"
            contract.write_text("채운 계약\n", encoding="utf-8")
            forced = run_bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG", force=True)
            fresh = run_bootstrap(temp / "fresh", "my-game", "My Game", "Godot", ["Windows"], "RPG", dry_run=True)
            # --force still writes every path a fresh install writes, filled-in documents included.
            self.assertEqual(sorted(item.relative for item in fresh.changes), sorted(item.relative for item in forced.changes))
            self.assertNotEqual("채운 계약\n", contract.read_text(encoding="utf-8"))
            self.assertIsNotNone(forced.backup_dir)
            backup = forced.backup_dir.relative_to(target.resolve()).as_posix()
            self.assertTrue(backup.startswith(".game-planner/backups/"), backup)
            saved = forced.backup_dir / "docs/foundation/GAME_CONTRACT.md"
            self.assertEqual("채운 계약\n", saved.read_text(encoding="utf-8"))
            self.assertIn("docs/foundation/GAME_CONTRACT.md", forced.backed_up)
            self.assertNotIn("docs/foundation/CONTEXT.md", forced.backed_up)

    def test_dry_run_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "새 게임"
            planned = run_bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG", dry_run=True)
            self.assertFalse(target.exists())
            self.assertIn("docs/foundation/GAME_CONTRACT.md", [item.relative for item in planned.changes])

            bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG")
            (target / "docs/foundation/GAME_CONTRACT.md").write_text("채운 계약\n", encoding="utf-8")
            (target / ".game-planner/tools/wiki_lint.py").unlink()
            before = snapshot(target)
            forced = run_bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG", force=True, dry_run=True)
            upgraded = run_upgrade(target, dry_run=True)
            self.assertEqual(before, snapshot(target))
            self.assertIn("docs/foundation/GAME_CONTRACT.md", forced.backed_up)
            self.assertIn(".game-planner/tools/wiki_lint.py", [item.relative for item in upgraded.changes])
            self.assertFalse((target / ".game-planner/backups").exists())

    def test_upgrade_refreshes_managed_files_and_leaves_user_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            release = make_release(temp / "release", "9.9.0")
            plan = temp / "기획서.md"
            plan.write_text("# 기획서\n", encoding="utf-8")
            target = self.install(temp, release, plan=plan)
            (target / "docs/foundation/GAME_CONTRACT.md").write_text("# 채운 계약\n", encoding="utf-8")
            handoff = target / ".game-planner/templates/HANDOFF.template.md"
            append_line(handoff, "project note")
            config_path = target / ".game-planner/config.json"
            config = json.loads(config_path.read_text(encoding="utf-8"))
            config["state"]["contract_status"] = "approved"
            config["documents"]["reviews"] = "docs/reviews"
            config["custom_key"] = {"kept": True}
            write_json(config_path, config)
            user_files = snapshot(target, skip=gameplanner_owned)

            append_line(release / "scripts/wiki_lint.py", "# release 9.9.1")
            append_line(release / "templates/GAME_CONTRACT.template.md", "- New field: UNSET")
            append_line(release / "templates/WIKI_SCHEMA.template.md", "- New wiki rule")
            append_line(release / "templates/HANDOFF.template.md", "- New handoff field")
            set_version(release, "9.9.1")
            outcome = run_upgrade(target, repo_root=release)

            self.assertEqual(user_files, snapshot(target, skip=gameplanner_owned))
            tool = target / ".game-planner/tools/wiki_lint.py"
            self.assertEqual(file_hash(release / "scripts/wiki_lint.py"), file_hash(tool))
            self.assertIn("project note", handoff.read_text(encoding="utf-8"))
            self.assertIn(".game-planner/templates/HANDOFF.template.md", [relative for relative, _ in outcome.kept])
            self.assertIn("- New wiki rule", (target / ".game-wiki/SCHEMA.md").read_text(encoding="utf-8"))
            self.assertIn("docs/foundation/GAME_CONTRACT.md", [relative for relative, _, _ in outcome.manual])
            merged = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertEqual("9.9.1", merged["game_planner_version"])
            for key in ("state", "created_at", "custom_key", "project_slug"):
                self.assertEqual(config[key], merged[key])
            self.assertEqual("docs/reviews", merged["documents"]["reviews"])
            self.assertIsNotNone(outcome.backup_dir)
            old_tool = (outcome.backup_dir / ".game-planner/tools/wiki_lint.py").read_text(encoding="utf-8")
            self.assertNotIn("# release 9.9.1", old_tool)
            record = json.loads((target / ".game-planner/install.json").read_text(encoding="utf-8"))
            self.assertEqual("9.9.1", record["game_planner_version"])
            self.assertEqual("install record", record["previous"]["judged_by"])
            self.assertEqual([], run_upgrade(target, repo_root=release).changes)

    def test_upgrade_keeps_an_edited_wiki_schema(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            release = make_release(temp / "release", "9.9.0")
            target = self.install(temp, release)
            schema = target / ".game-wiki/SCHEMA.md"
            append_line(schema, "- 우리 프로젝트 규칙")
            edited = schema.read_bytes()
            append_line(release / "templates/WIKI_SCHEMA.template.md", "- New wiki rule")
            set_version(release, "9.9.1")
            outcome = run_upgrade(target, repo_root=release)
            self.assertEqual(edited, schema.read_bytes())
            self.assertIn(".game-wiki/SCHEMA.md", [relative for relative, _ in outcome.kept])
            self.assertIn(".game-wiki/SCHEMA.md", [relative for relative, _, _ in outcome.manual])

    def test_upgrade_without_record_compares_with_the_baseline_tag(self) -> None:
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            temp = Path(temp)
            release = make_release(temp / "release", "0.2.0")
            env = dict(os.environ)
            for role in ("AUTHOR", "COMMITTER"):
                env[f"GIT_{role}_NAME"] = "GamePlanner Test"
                env[f"GIT_{role}_EMAIL"] = "test@example.invalid"
            for command in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "release 0.2.0"], ["tag", "v0.2.0"]):
                done = subprocess.run(["git", "-C", str(release), *command], capture_output=True, env=env)
                if done.returncode != 0:
                    self.skipTest(f"git {command[0]} failed: {done.stderr.decode('utf-8', 'replace')}")
            # A project installed before install records existed, like the first real project.
            target = self.install(temp, release)
            (target / ".game-planner/install.json").unlink()
            config_path = target / ".game-planner/config.json"
            config = json.loads(config_path.read_text(encoding="utf-8"))
            config["game_planner_version"] = "0.1.0"
            config["documents"].update(decisions="docs/decisions", reviews="docs/reviews")
            write_json(config_path, config)
            edited = target / ".game-planner/schemas/incident.schema.json"
            append_line(edited, "")

            append_line(release / "scripts/wiki_lint.py", "# release 0.3.0")
            append_line(release / "templates/GAME_CONTRACT.template.md", "- New field: UNSET")
            set_version(release, "0.3.0")
            outcome = run_upgrade(target, repo_root=release)

            self.assertIn("judged by git show v0.2.0", outcome.summary)
            tool = target / ".game-planner/tools/wiki_lint.py"
            self.assertEqual(file_hash(release / "scripts/wiki_lint.py"), file_hash(tool))
            self.assertIn(".game-planner/schemas/incident.schema.json", [relative for relative, _ in outcome.kept])
            self.assertIn("docs/foundation/GAME_CONTRACT.md", [relative for relative, _, _ in outcome.manual])
            merged = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertEqual("0.3.0", merged["game_planner_version"])
            self.assertEqual("docs/decisions", merged["documents"]["decisions"])
            record = json.loads((target / ".game-planner/install.json").read_text(encoding="utf-8"))
            self.assertEqual(
                {"game_planner_version": None, "config_game_planner_version": "0.1.0", "judged_by": "git show v0.2.0"},
                record["previous"],
            )
            again = run_upgrade(target, repo_root=release)
            self.assertIn("judged by install record", again.summary)
            self.assertEqual([], again.changes)

    def test_upgrade_without_record_or_readable_baseline_keeps_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            release = make_release(temp / "release", "0.2.0")  # not a Git repository: no v0.2.0 to read
            target = self.install(temp, release)
            (target / ".game-planner/install.json").unlink()
            append_line(release / "scripts/wiki_lint.py", "# newer")
            outcome = run_upgrade(target, repo_root=release)
            self.assertTrue(any("could not be read" in note for note in outcome.notices), outcome.notices)
            self.assertIn(".game-planner/tools/wiki_lint.py", [relative for relative, _ in outcome.kept])
            self.assertNotIn("# newer", (target / ".game-planner/tools/wiki_lint.py").read_text(encoding="utf-8"))
            self.assertTrue((target / ".game-planner/install.json").is_file())

    def test_upgrade_needs_an_installed_project(self) -> None:
        from scripts.bootstrap_project import UpgradeError

        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(UpgradeError, "does not exist"):
                run_upgrade(Path(temp))

    def test_merge_config_rules(self) -> None:
        fresh = build_config("my-game", "My Game", "Godot", ["Windows"], "RPG", None, False)
        old = {
            "schema_version": "1.0",
            "game_planner_version": "0.1.0",
            "project_slug": "my-game",
            "game_title": "Old Title",
            "created_at": "2026-01-01",
            "skill_sequence": ["00"],
            "tools": {"validate_work_order": "custom.py"},
            "skills_installed": True,
            "state": {"current_stage": "05", "contract_status": "approved", "source_plan": None},
            "documents": {"game_contract": "docs/custom-contract.md", "reviews": "docs/reviews"},
            "hand_key": [1, 2],
        }
        merged, changed = merge_config(old, fresh)
        self.assertEqual("1.1", merged["schema_version"])
        for key in ("game_planner_version", "tools", "skill_sequence"):
            self.assertEqual(fresh[key], merged[key])
        for key in ("project_slug", "game_title", "created_at", "skills_installed", "state", "hand_key"):
            self.assertEqual(old[key], merged[key])
        self.assertEqual("docs/custom-contract.md", merged["documents"]["game_contract"])
        self.assertEqual("docs/reviews", merged["documents"]["reviews"])
        self.assertEqual(fresh["documents"]["design_spec"], merged["documents"]["design_spec"])
        self.assertEqual(fresh["verification_commands"], merged["verification_commands"])
        self.assertIn("+documents.design_spec", changed)
        untouched, _ = merge_config(dict(old, schema_version="2.0"), fresh)
        self.assertEqual("2.0", untouched["schema_version"])


TOOL_SPECIFIC_WORDS = ("Claude", "Codex", "Gemini", "Antigravity", "agy", ".claude/", ".codex/", ".gemini/", ".agent/")
OWN_LINE_RULE = "- 스킬을 자동으로 불러오지 않는 도구에서는 해당 파일을 직접 읽고 따른다."


def blocks_in(path: Path) -> int:
    return path.read_text(encoding="utf-8").count(AGENTS_BLOCK_START)


def block_lines(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    begin = text.index(AGENTS_BLOCK_START)
    end = text.index(AGENTS_BLOCK_END) + len(AGENTS_BLOCK_END)
    return text[begin:end].splitlines()


class AgentsOptionTests(unittest.TestCase):
    def install(self, temp: Path, release: Path = REPO_ROOT, **options):
        target = temp / "게임 저장소"
        outcome = run_bootstrap(
            target, "my-game", "My Game", "Godot", ["Windows"], "RPG", repo_root=release, **options
        )
        return target, outcome

    def record(self, target: Path) -> dict:
        return json.loads((target / ".game-planner/install.json").read_text(encoding="utf-8"))

    def test_default_writes_only_the_agents_block(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target, outcome = self.install(Path(temp))
            self.assertTrue((target / "AGENTS.md").is_file())
            self.assertFalse((target / "CLAUDE.md").exists())
            self.assertFalse((target / "GEMINI.md").exists())
            self.assertEqual(["codex"], outcome.agents)
            record = self.record(target)
            self.assertEqual(["codex"], record["agents"])
            self.assertEqual(["AGENTS.md"], sorted(record["blocks"]))

    def test_claude_gets_a_short_block_that_imports_agents_md(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target, _ = self.install(Path(temp), agents="claude")
            lines = block_lines(target / "CLAUDE.md")
            self.assertLessEqual(len(lines), 10, lines)
            self.assertIn("@AGENTS.md", lines)
            self.assertIn("game-planner", "\n".join(lines))
            self.assertTrue((target / "AGENTS.md").is_file())
            self.assertFalse((target / "GEMINI.md").exists())

    def test_gemini_gets_a_block_that_imports_agents_md(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target, _ = self.install(Path(temp), agents="gemini")
            lines = block_lines(target / "GEMINI.md")
            self.assertIn("@AGENTS.md", lines)
            self.assertNotIn("game-production-router", "\n".join(lines))
            self.assertFalse((target / "CLAUDE.md").exists())

    def test_antigravity_alone_adds_no_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            target, outcome = self.install(temp, agents="antigravity")
            codex_target, codex = self.install(temp / "codex")
            self.assertFalse((target / "CLAUDE.md").exists())
            self.assertFalse((target / "GEMINI.md").exists())
            self.assertEqual(
                sorted(item.relative for item in codex.changes), sorted(item.relative for item in outcome.changes)
            )
            self.assertEqual(["antigravity"], self.record(target)["agents"])

    def test_every_agent_in_declared_order_and_a_rerun_keeps_one_block(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "게임 저장소"
            target.mkdir()
            claude = target / "CLAUDE.md"
            claude.write_text("# 팀 규칙\n\n- 이 줄은 남는다\n", encoding="utf-8")
            run_bootstrap(
                target, "my-game", "My Game", "Godot", ["Windows"], "RPG", agents="gemini,CLAUDE, codex,antigravity"
            )
            again = run_bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG", agents="gemini,claude")
            for name in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
                self.assertEqual(1, blocks_in(target / name), name)
                self.assertEqual(1, (target / name).read_text(encoding="utf-8").count(AGENTS_BLOCK_END), name)
            self.assertTrue(claude.read_text(encoding="utf-8").startswith("# 팀 규칙\n\n- 이 줄은 남는다\n"))
            record = self.record(target)
            self.assertEqual(["codex", "claude", "antigravity", "gemini"], record["agents"])
            self.assertEqual(["codex", "claude", "antigravity", "gemini"], again.agents)
            for name in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
                block = "\n".join(block_lines(target / name))
                self.assertEqual(content_hash(block), record["blocks"][name], name)

    def test_unknown_agent_fails_before_writing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "game"
            with self.assertRaisesRegex(ValueError, "choose from codex, claude, antigravity, gemini"):
                run_bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG", agents="codex,cursor")
            self.assertFalse(target.exists())

    def test_upgrade_refreshes_the_recorded_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            release = make_release(temp / "release", "9.9.0")
            target, _ = self.install(temp, release, agents="claude,gemini")
            gemini = target / "GEMINI.md"
            append_line(gemini, "\n- 블록 밖 메모")
            template = release / "templates/CLAUDE_BLOCK.template.md"
            template.write_text(
                template.read_text(encoding="utf-8").replace("## GamePlanner", "## GamePlanner (9.9.1)"),
                encoding="utf-8",
            )
            set_version(release, "9.9.1")
            outcome = run_upgrade(target, repo_root=release)
            self.assertIn("## GamePlanner (9.9.1)", (target / "CLAUDE.md").read_text(encoding="utf-8"))
            self.assertIn("- 블록 밖 메모", gemini.read_text(encoding="utf-8"))
            self.assertEqual(["claude", "gemini"], outcome.agents)
            record = self.record(target)
            self.assertEqual(["claude", "gemini"], record["agents"])
            claude_block = "\n".join(block_lines(target / "CLAUDE.md"))
            self.assertEqual(content_hash(claude_block), record["blocks"]["CLAUDE.md"])
            self.assertEqual([], run_upgrade(target, repo_root=release).changes)

    def test_upgrade_keeps_a_hand_edited_block(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            release = make_release(temp / "release", "9.9.0")
            target, _ = self.install(temp, release, agents="claude")
            claude = target / "CLAUDE.md"
            edited = claude.read_text(encoding="utf-8").replace("@AGENTS.md", "@AGENTS.md\n- 우리 메모")
            claude.write_text(edited, encoding="utf-8")
            template = release / "templates/CLAUDE_BLOCK.template.md"
            template.write_text(template.read_text(encoding="utf-8").replace("## GamePlanner", "## GP"), encoding="utf-8")
            outcome = run_upgrade(target, repo_root=release)
            self.assertIn("- 우리 메모", claude.read_text(encoding="utf-8"))
            self.assertIn("CLAUDE.md (GamePlanner block)", [relative for relative, _ in outcome.kept])

    def test_upgrade_with_agents_adds_a_block_and_rewrites_the_record(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            target, _ = self.install(temp)
            planned = run_upgrade(target, agents="codex,claude", dry_run=True)
            self.assertFalse((target / "CLAUDE.md").exists())
            self.assertIn("CLAUDE.md", [item.relative for item in planned.changes])
            self.assertEqual((["codex"], ["codex", "claude"]), (planned.previous_agents, planned.agents))

            run_upgrade(target, agents="codex,claude")
            self.assertIn("@AGENTS.md", block_lines(target / "CLAUDE.md"))
            record = self.record(target)
            self.assertEqual(["codex", "claude"], record["agents"])
            self.assertIn("CLAUDE.md", record["blocks"])
            self.assertEqual([], run_upgrade(target).changes)

    def test_upgrade_leaves_the_block_of_a_dropped_agent(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            target, _ = self.install(temp, agents="codex,claude,gemini")
            before = (target / "CLAUDE.md").read_bytes()
            outcome = run_upgrade(target, agents="codex,gemini")
            self.assertEqual(before, (target / "CLAUDE.md").read_bytes())
            record = self.record(target)
            self.assertEqual(["codex", "gemini"], record["agents"])
            self.assertNotIn("CLAUDE.md", record["blocks"])
            self.assertIn("GEMINI.md", record["blocks"])
            self.assertTrue(any("CLAUDE.md" in notice and "no longer managed" in notice for notice in outcome.notices))

    def test_upgrade_of_a_record_without_agents_means_codex(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target, _ = self.install(Path(temp))
            path = target / ".game-planner/install.json"
            record = self.record(target)
            del record["agents"]
            write_json(path, record)
            outcome = run_upgrade(target)
            self.assertEqual(["codex"], outcome.agents)
            self.assertFalse((target / "CLAUDE.md").exists())
            self.assertEqual(["codex"], self.record(target)["agents"])

    def test_upgrade_rejects_an_unknown_agent(self) -> None:
        from scripts.bootstrap_project import UpgradeError

        with tempfile.TemporaryDirectory() as temp:
            target, _ = self.install(Path(temp))
            with self.assertRaisesRegex(UpgradeError, "choose from"):
                run_upgrade(target, agents="claude-code")

    def test_agents_block_keeps_the_foundation_skill_and_the_read_it_yourself_rule(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target, _ = self.install(Path(temp))
            lines = block_lines(target / "AGENTS.md")
            self.assertTrue(any(".agents/skills/my-game-foundation/SKILL.md" in line for line in lines))
            self.assertIn(OWN_LINE_RULE, lines)
            self.assertIn("python .game-planner/tools/gp.py status", "\n".join(lines))

    def test_agents_block_template_names_no_tool(self) -> None:
        text = (REPO_ROOT / "templates/AGENTS_BLOCK.template.md").read_text(encoding="utf-8")
        for word in TOOL_SPECIFIC_WORDS:
            self.assertNotIn(word, text)
        self.assertIn(OWN_LINE_RULE, text.splitlines())


if __name__ == "__main__":
    unittest.main()
