"""Command-line runs with Korean paths and failure cases.

Children run the way an agent runs them: stdout is a pipe and no encoding is forced. Output is
decoded strictly as UTF-8, so a Windows code page such as cp949 fails these tests.
"""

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

from scripts.gp import INSTALL_RECORD, content_hash
from scripts.install_upstreams import install_one

REPO_ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP = "scripts/bootstrap_project.py"
UPSTREAMS = "scripts/install_upstreams.py"
ENV = {key: value for key, value in os.environ.items() if key not in {"PYTHONIOENCODING", "PYTHONUTF8"}}


def run_script(script: str, *args: str, cwd: Path | None = None) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(REPO_ROOT / script), *args], cwd=cwd, capture_output=True, env=ENV)
    return done.returncode, done.stdout.decode("utf-8") + done.stderr.decode("utf-8")


def crlf_files(root: Path) -> list[str]:
    return sorted(
        path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file() and b"\r\n" in path.read_bytes()
    )


class BootstrapCommandTests(unittest.TestCase):
    def test_korean_paths_survive_a_pipe(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            plan = temp / "기획서 원본.md"
            plan.write_text("# 기획서\n", encoding="utf-8")
            code, out = run_script(BOOTSTRAP, str(temp / "게임 저장소"), "--slug", "my-game", "--plan", str(plan))
            self.assertEqual(0, code, out)
            self.assertIn("+ docs/foundation/source/기획서 원본.md", out)
            self.assertIn("Next: ask the agent to run 02-game-foundation-director in INTAKE mode.", out)

    def test_bad_arguments_exit_with_2_and_write_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            cases = [
                ([str(temp / "a"), "--slug", "My Game"], "kebab-case"),
                ([str(temp / "b"), "--slug", "my-game", "--plan", str(temp / "없는 기획서.md")], "없는 기획서.md"),
                ([str(temp / "c")], "--slug"),
                ([str(temp / "d"), "--upgrade"], "does not exist"),
                ([str(temp / "e"), "--upgrade", "--slug", "my-game"], "do not combine"),
                ([str(temp / "f"), "--slug", "my-game", "--agents", "codex,cursor"], "choose from codex, claude"),
            ]
            for args, needle in cases:
                code, out = run_script(BOOTSTRAP, *args)
                self.assertEqual(2, code, out)
                self.assertIn(needle, out)
                self.assertFalse(Path(args[0]).exists(), args)

    def test_force_prints_the_backup_folder(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "게임"
            self.assertEqual(0, run_script(BOOTSTRAP, str(target), "--slug", "my-game")[0])
            contract = target / "docs/foundation/GAME_CONTRACT.md"
            contract.write_text("채운 계약\n", encoding="utf-8")
            code, out = run_script(BOOTSTRAP, str(target), "--slug", "my-game", "--force")
            self.assertEqual(0, code, out)
            line = next(text for text in out.splitlines() if text.startswith("Backed up"))
            folder = line.split(" to ", 1)[1].split("/ before", 1)[0]
            self.assertTrue(folder.startswith(".game-planner/backups/"), line)
            saved = target / folder / "docs/foundation/GAME_CONTRACT.md"
            self.assertEqual("채운 계약\n", saved.read_text(encoding="utf-8"))

    def test_agents_install_and_upgrade_with_agents(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "게임"
            code, out = run_script(BOOTSTRAP, str(target), "--slug", "my-game", "--agents", "claude,codex")
            self.assertEqual(0, code, out)
            self.assertIn("Agents: codex, claude", out)
            self.assertIn("+ CLAUDE.md", out)
            self.assertFalse((target / "GEMINI.md").exists())

            code, out = run_script(BOOTSTRAP, str(target), "--upgrade", "--agents", "codex,gemini", "--dry-run")
            self.assertEqual(0, code, out)
            self.assertIn("Agents: codex, claude -> codex, gemini", out)
            self.assertIn("+ GEMINI.md (GamePlanner block created)", out)
            self.assertIn("CLAUDE.md keeps its GamePlanner block, but it is no longer managed", out)
            self.assertFalse((target / "GEMINI.md").exists())

            code, out = run_script(BOOTSTRAP, str(target), "--upgrade", "--agents", "codex,gemini")
            self.assertEqual(0, code, out)
            self.assertTrue((target / "GEMINI.md").is_file())
            self.assertTrue((target / "CLAUDE.md").is_file())
            record = json.loads((target / INSTALL_RECORD).read_text(encoding="utf-8"))
            self.assertEqual(["codex", "gemini"], record["agents"])

            code, out = run_script(BOOTSTRAP, str(target), "--upgrade", "--agents", "claude-code")
            self.assertEqual(2, code, out)
            self.assertIn("choose from", out)

    def test_upgrade_dry_run_lists_changes_and_documents_to_move(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "게임"
            self.assertEqual(0, run_script(BOOTSTRAP, str(target), "--slug", "my-game")[0])
            # Pretend an older release installed one tool and the contract template.
            record_path = target / INSTALL_RECORD
            record = json.loads(record_path.read_text(encoding="utf-8"))
            tool = target / ".game-planner/tools/wiki_lint.py"
            tool.write_text("# older wiki_lint\n", encoding="utf-8")
            record["managed"][".game-planner/tools/wiki_lint.py"] = content_hash("# older wiki_lint\n")
            record["document_templates"]["docs/foundation/GAME_CONTRACT.md"]["sha256"] = "0" * 64
            record_path.write_text(json.dumps(record), encoding="utf-8")

            code, out = run_script(BOOTSTRAP, str(target), "--upgrade", "--dry-run")
            self.assertEqual(0, code, out)
            self.assertIn("~ .game-planner/tools/wiki_lint.py (updated)", out)
            self.assertIn("이미 채운 문서에는 반영되지 않는다", out)
            self.assertIn("- docs/foundation/GAME_CONTRACT.md", out)
            self.assertIn("Would back up", out)
            self.assertIn("Dry run: nothing was written.", out)
            self.assertEqual("# older wiki_lint\n", tool.read_text(encoding="utf-8"))

            code, out = run_script(BOOTSTRAP, str(target), "--upgrade")
            self.assertEqual(0, code, out)
            self.assertIn("Backed up", out)
            self.assertIn(".game-planner/backups/", out)
            self.assertNotIn("older", tool.read_text(encoding="utf-8"))


class LineEndingTests(unittest.TestCase):
    def test_new_files_are_lf_and_existing_files_keep_their_line_endings(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            target = temp / "게임"
            target.mkdir()
            agents = b"# Rules\r\n\r\n- keep\r\n"
            claude = b"# Claude\r\n\r\n- keep\r\n"
            attributes = b"*.png binary\r\n"
            (target / "AGENTS.md").write_bytes(agents)
            (target / "CLAUDE.md").write_bytes(claude)
            (target / ".gitattributes").write_bytes(attributes)
            plan = temp / "plan.md"
            plan.write_bytes(b"# Plan\n")
            code, out = run_script(BOOTSTRAP, str(target), "--slug", "my-game", "--plan", str(plan), "--gitattributes")
            self.assertEqual(0, code, out)
            kept = {"AGENTS.md", "CLAUDE.md", ".gitattributes"}
            self.assertEqual([], [relative for relative in crlf_files(target) if relative not in kept])
            for name, original in (("AGENTS.md", agents), (".gitattributes", attributes)):
                data = (target / name).read_bytes()
                self.assertTrue(data.startswith(original), name)
                self.assertEqual(data.count(b"\n"), data.count(b"\r\n"), name)
            self.assertIn(b"# game-planner:start", (target / ".gitattributes").read_bytes())
            self.assertEqual(claude, (target / "CLAUDE.md").read_bytes())

            code, out = run_script(BOOTSTRAP, str(target), "--upgrade")
            self.assertEqual(0, code, out)
            self.assertEqual(claude, (target / "CLAUDE.md").read_bytes())
            self.assertEqual([], [relative for relative in crlf_files(target) if relative not in kept])

    def test_gitattributes_is_optional(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            self.assertEqual(0, run_script(BOOTSTRAP, str(temp / "a"), "--slug", "my-game")[0])
            self.assertFalse((temp / "a/.gitattributes").exists())
            self.assertEqual(0, run_script(BOOTSTRAP, str(temp / "b"), "--slug", "my-game", "--gitattributes")[0])
            data = (temp / "b/.gitattributes").read_bytes()
            self.assertNotIn(b"\r\n", data)
            self.assertIn(b".game-planner/** text=auto eol=lf", data)


class RepositoryCommandTests(unittest.TestCase):
    def test_validate_repository_passes_and_reports_failures(self) -> None:
        code, out = run_script("scripts/validate_repository.py")
        self.assertEqual(0, code, out)
        self.assertIn("GamePlanner validation PASS", out)
        with tempfile.TemporaryDirectory() as temp:
            copy = Path(temp) / "저장소 사본"
            shutil.copytree(REPO_ROOT, copy, ignore=shutil.ignore_patterns(".git", "__pycache__", ".venv", ".game-planner"))
            (copy / "docs/한글 문서.md").write_text("[링크](없는 파일.md)\n", encoding="utf-8")
            (copy / "CATALOG.md").unlink()
            code, out = run_script("scripts/validate_repository.py", "--root", str(copy))
            self.assertEqual(1, code, out)
            self.assertIn("한글 문서.md: broken local link: 없는 파일.md", out)
            self.assertIn("missing required file: CATALOG.md", out)


class UpstreamCommandTests(unittest.TestCase):
    def test_dry_run_does_not_claim_an_install(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "업스트림 폴더"
            code, out = run_script(
                UPSTREAMS, "--id", "game-ui-ux-rules", "--dry-run", "--destination", str(destination)
            )
            self.assertEqual(0, code, out)
            self.assertIn("would install game-ui-ux-rules", out)
            self.assertFalse(any(line.startswith("installed ") for line in out.splitlines()), out)
            self.assertIn("업스트림 폴더", out)
            self.assertFalse(destination.exists())

    def test_list_and_failures(self) -> None:
        code, out = run_script(UPSTREAMS, "--list")
        self.assertEqual(0, code, out)
        self.assertIn("reference-only", out)
        code, out = run_script(UPSTREAMS)
        self.assertEqual(2, code, out)
        self.assertIn("no installable upstream selected", out)
        with tempfile.TemporaryDirectory() as temp:
            code, out = run_script(UPSTREAMS, "--lock", str(Path(temp) / "없는 lock.json"), "--all")
            self.assertEqual(1, code, out)
            self.assertIn("failed to read upstream lock", out)

    def test_install_one_refuses_existing_targets(self) -> None:
        upstream = {"id": "demo", "repository": "owner/demo", "ref": "0" * 40}
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp)
            (destination / "demo").mkdir()
            with self.assertRaisesRegex(RuntimeError, "not a git repository"):
                install_one(upstream, destination, update=False, dry_run=True)
            (destination / "demo/.git").mkdir()
            with self.assertRaisesRegex(RuntimeError, "already exists"):
                install_one(upstream, destination, update=False, dry_run=True)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                install_one(upstream, destination, update=True, dry_run=True)
            self.assertIn("would install demo", out.getvalue())
            self.assertNotIn("\ninstalled", "\n" + out.getvalue())


if __name__ == "__main__":
    unittest.main()
