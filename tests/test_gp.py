from pathlib import Path
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts import gp, validate_work_order, wiki_lint
from scripts.bootstrap_project import bootstrap

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_WORK_ORDER = REPO_ROOT / "examples/tactical-dungeon/work-order.json"
EXAMPLE_WIKI = REPO_ROOT / "examples/tactical-dungeon/.game-wiki"
# Run children the way an agent does: stdout is a pipe and no encoding is forced.
ENV = {key: value for key, value in os.environ.items() if key not in {"PYTHONIOENCODING", "PYTHONUTF8"}}


def run_python(script: Path, *args: str, cwd: Path) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(script), *args], cwd=cwd, capture_output=True, env=ENV)
    return done.returncode, done.stdout.decode("utf-8") + done.stderr.decode("utf-8")


def call(main, *args: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(args))
    return code, out.getvalue()


def install(temp: Path, **options) -> Path:
    target = temp / "게임"
    bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG", **options)
    return target


class HashTests(unittest.TestCase):
    def test_content_hash_ignores_only_line_endings(self) -> None:
        lf = gp.content_hash(b"a\nb\n")
        self.assertEqual(lf, gp.content_hash(b"a\r\nb\r\n"))
        self.assertEqual(lf, gp.content_hash(b"a\rb\r"))
        self.assertEqual(lf, gp.content_hash("a\nb\n"))
        self.assertNotEqual(lf, gp.content_hash(b"a\nb"))

    def test_file_hash_of_a_missing_file_is_none(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            self.assertIsNone(gp.file_hash(Path(temp) / "없음.md"))
            self.assertIsNone(gp.file_hash(Path(temp)))

    def test_hashing_lives_in_gp_only(self) -> None:
        users = sorted(
            path.name for path in (REPO_ROOT / "scripts").glob("*.py") if "hashlib" in path.read_text(encoding="utf-8")
        )
        self.assertEqual(["gp.py"], users)


class InstallRecordTests(unittest.TestCase):
    def test_record_holds_source_version_hashes_and_plan(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            plan = temp / "기획서 원본.md"
            plan.write_bytes("# 기획서\r\n\r\n- 핵심 루프\r\n".encode("utf-8"))
            target = install(temp, plan=plan)
            record = json.loads((target / gp.INSTALL_RECORD).read_text(encoding="utf-8"))
            plugin = json.loads((REPO_ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(plugin["version"], record["game_planner_version"])
            self.assertEqual({"commit", "dirty"}, set(record["source"]))
            if record["source"]["commit"] is not None:
                self.assertRegex(record["source"]["commit"], r"^[0-9a-f]{40}$")
                self.assertIsInstance(record["source"]["dirty"], bool)
            for name in ("gp.py", "validate_work_order.py", "wiki_lint.py"):
                self.assertIn(f".game-planner/tools/{name}", record["managed"])
            for relative, expected in record["managed"].items():
                self.assertEqual(expected, gp.file_hash(target / relative), relative)
            schema = ".game-wiki/SCHEMA.md"
            self.assertEqual(gp.file_hash(target / schema), record["wiki_schema"][schema])
            self.assertEqual(["AGENTS.md"], list(record["blocks"]))
            self.assertEqual("docs/foundation/source/기획서 원본.md", record["plan"]["path"])
            self.assertEqual(gp.content_hash(plan.read_bytes()), record["plan"]["sha256"])
            intake = (target / "docs/foundation/PLAN_INTAKE.md").read_text(encoding="utf-8")
            line = next(text for text in intake.splitlines() if text.startswith("- Plan version"))
            self.assertIn(f"sha256:{record['plan']['sha256']}", line)
            self.assertIn(record["plan"]["modified_at"], line)

    def test_status_shows_the_record_and_points_at_hand_edits(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = install(Path(temp))
            code, out = call(gp.main, "status", "--root", str(target))
            self.assertEqual(0, code, out)
            self.assertIn("match the record", out)
            self.assertNotIn("edited by hand", out)

            tool = target / ".game-planner/tools/wiki_lint.py"
            tool.write_bytes(tool.read_bytes().replace(b"\n", b"\r\n"))  # line endings only: not an edit
            schema = target / ".game-planner/schemas/work-order.schema.json"
            schema.write_text(schema.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            (target / ".game-planner/templates/HANDOFF.template.md").unlink()
            code, out = call(gp.main, "status", "--root", str(target))
            self.assertEqual(0, code, out)
            edited = out.split("edited by hand", 1)[1].split("Managed files missing", 1)[0]
            self.assertIn(".game-planner/schemas/work-order.schema.json", edited)
            self.assertNotIn("wiki_lint.py", edited)
            self.assertIn(".game-planner/templates/HANDOFF.template.md", out.split("Managed files missing", 1)[1])

    def test_status_without_a_record_points_at_upgrade(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = install(Path(temp))
            (target / gp.INSTALL_RECORD).unlink()
            code, out = call(gp.main, "status", "--root", str(target))
            self.assertEqual(1, code, out)
            self.assertIn("--upgrade", out)

    def test_status_shows_the_project_state_after_the_record(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = install(Path(temp))
            config_path = target / gp.CONFIG_FILE
            config = json.loads(config_path.read_text(encoding="utf-8"))
            config["state"]["current_stage"] = "06"
            config["state"]["contract_status"] = "approved"
            config["state"]["source_plan"] = "docs/foundation/source/기획서.md"
            config["verification_commands"]["build"] = "godot --headless --export-release"
            config_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
            code, out = call(gp.main, "status", "--root", str(target))
            self.assertEqual(0, code, out)
            self.assertLess(out.index("match the record"), out.index("Project state"))
            for line in (
                "- Current stage: 06",
                "- Contract status: approved",
                "- Source plan: docs/foundation/source/기획서.md",
                "- Profile: (not set)",
                "- Skills installed: false",
                "- Verification commands still UNSET: test, run",
            ):
                self.assertIn(line, out)

    def test_status_shows_the_agents_and_each_guidance_block(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = install(Path(temp), agents="codex,claude,gemini")
            code, out = call(gp.main, "status", "--root", str(target))
            self.assertEqual(0, code, out)
            self.assertIn("- Agents: codex, claude, gemini", out)
            self.assertIn(
                "- Guidance blocks: AGENTS.md matches the record; CLAUDE.md matches the record; "
                "GEMINI.md matches the record",
                out,
            )

            claude = target / "CLAUDE.md"
            edited = claude.read_text(encoding="utf-8").replace("@AGENTS.md", "@AGENTS.md\n- 메모")
            claude.write_text(edited, encoding="utf-8")
            (target / "GEMINI.md").unlink()
            code, out = call(gp.main, "status", "--root", str(target))
            self.assertIn("CLAUDE.md differs from the record; GEMINI.md missing", out)
            self.assertIn("- CLAUDE.md (GamePlanner block)", out.split("edited by hand", 1)[1])
            self.assertIn("- GEMINI.md (GamePlanner block)", out.split("Managed files missing", 1)[1])

            record_path = target / gp.INSTALL_RECORD
            record = json.loads(record_path.read_text(encoding="utf-8"))
            del record["agents"]
            record_path.write_text(json.dumps(record), encoding="utf-8")
            code, out = call(gp.main, "status", "--root", str(target))
            self.assertIn("- Agents: codex (not recorded; installed before --agents existed)", out)

    def test_status_survives_a_missing_broken_or_partial_config(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = install(Path(temp))
            config_path = target / gp.CONFIG_FILE
            config_path.write_text('{"state": {"current_stage": "02"}, "verification_commands": {}}', encoding="utf-8")
            code, out = call(gp.main, "status", "--root", str(target))
            self.assertEqual(0, code, out)
            self.assertIn("- Current stage: 02", out)
            self.assertIn("- Contract status: (missing in config.json)", out)
            self.assertIn("- Skills installed: (missing in config.json)", out)
            self.assertIn("- Verification commands still UNSET: none", out)

            config_path.write_text("{not json", encoding="utf-8")
            code, out = call(gp.main, "status", "--root", str(target))
            self.assertEqual(0, code, out)
            self.assertIn("cannot read .game-planner/config.json", out)

            config_path.write_text("[]", encoding="utf-8")
            code, out = call(gp.main, "status", "--root", str(target))
            self.assertEqual(0, code, out)
            self.assertIn("must contain a JSON object", out)

            config_path.unlink()
            code, out = call(gp.main, "status", "--root", str(target))
            self.assertEqual(0, code, out)
            self.assertIn("Project state: no .game-planner/config.json", out)

            (target / gp.INSTALL_RECORD).unlink()
            code, out = call(gp.main, "status", "--root", str(target))
            self.assertEqual(1, code, out)
            self.assertIn("--upgrade", out)
            self.assertIn("Project state: no .game-planner/config.json", out)

    def test_copied_gp_finds_the_project_from_a_subfolder(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = install(Path(temp))
            code, out = run_python(target / ".game-planner/tools/gp.py", "status", cwd=target / "docs")
            self.assertEqual(0, code, out)
            self.assertIn("GamePlanner install record", out)
            self.assertIn("- Current stage: 02", out)


class EntryToolTests(unittest.TestCase):
    def test_gp_alone_validates_work_orders_and_lints_wikis(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            folder = temp / "gp만 있는 폴더"
            folder.mkdir()
            shutil.copy2(REPO_ROOT / "scripts/gp.py", folder / "gp.py")
            bad = temp / "잘못된 작업지시.json"
            bad.write_text('{"work_order_id": "WO-1"}', encoding="utf-8")
            wiki = temp / "위키 폴더"
            shutil.copytree(EXAMPLE_WIKI, wiki)
            cases = [
                (["validate-work-order", str(EXAMPLE_WORK_ORDER)], 0, "Work Order validation PASS"),
                (["validate-work-order", str(bad)], 1, "Work Order validation FAILED"),
                (["validate-work-order", str(temp / "없는 파일.json")], 1, "없는 파일.json"),
                (["wiki-lint", str(wiki)], 0, "위키 폴더"),
                (["wiki-lint", str(temp / "없는 위키")], 1, "Wiki lint FAILED"),
            ]
            for args, expected, needle in cases:
                code, out = run_python(folder / "gp.py", *args, cwd=folder)
                self.assertEqual(expected, code, out)
                self.assertIn(needle, out)
            self.assertEqual(["gp.py"], sorted(path.name for path in folder.iterdir()))

    def test_wrappers_keep_their_names_and_exit_codes(self) -> None:
        self.assertIs(gp.validate_work_order, validate_work_order.validate_work_order)
        self.assertIs(gp.lint_wiki, wiki_lint.lint_wiki)
        self.assertEqual(0, call(validate_work_order.main, str(EXAMPLE_WORK_ORDER))[0])
        self.assertEqual(1, call(validate_work_order.main, str(REPO_ROOT / "no-such-work-order.json"))[0])
        self.assertEqual(0, call(wiki_lint.main, str(EXAMPLE_WIKI))[0])
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(1, call(wiki_lint.main, temp)[0])

    def test_copied_wrappers_run_and_leave_no_bytecode(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = install(Path(temp))
            tools = target / ".game-planner/tools"
            code, out = run_python(tools / "validate_work_order.py", str(EXAMPLE_WORK_ORDER), cwd=target)
            self.assertEqual(0, code, out)
            code, out = run_python(tools / "wiki_lint.py", ".game-wiki", cwd=target)
            self.assertEqual(0, code, out)
            self.assertEqual(
                ["gp.py", "validate_work_order.py", "wiki_lint.py"], sorted(path.name for path in tools.iterdir())
            )


if __name__ == "__main__":
    unittest.main()
