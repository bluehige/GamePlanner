from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

from scripts.bootstrap_project import AGENTS_BLOCK_END, AGENTS_BLOCK_START, bootstrap
from scripts.wiki_lint import lint_wiki

REPO_ROOT = Path(__file__).resolve().parents[1]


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
            self.assertIn(contract, skipped)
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
            self.assertIn(agents, skipped)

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


if __name__ == "__main__":
    unittest.main()
