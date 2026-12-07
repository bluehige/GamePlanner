"""scripts/install_user.py: copies of the entry skill in the tools' skill folders.

Every test passes a temporary --home; nothing is written to the real home folder.
"""

from pathlib import Path
import contextlib
import io
import json
import tempfile
import unittest

from scripts import generate, install_user
from scripts.gp import content_hash
from tests.test_generate import copy_inputs

REPO_ROOT = Path(__file__).resolve().parents[1]
ALL = "codex,claude,antigravity,gemini"
USER_COPIES = (".agents/skills/game-planner", ".claude/skills/game-planner", ".gemini/config/skills/game-planner")


def run(*args: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = install_user.main(list(args))
    return code, out.getvalue()


def snapshot(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def plugin_version() -> str:
    return json.loads((REPO_ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))["version"]


class InstallUserTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.temp = Path(self._temp.name).resolve()  # the script prints resolved paths (no short 8.3 names)
        self.home = self.temp / "home"

    def install(self, *extra: str) -> tuple[int, str]:
        return run("--agents", ALL, "--home", str(self.home), *extra)

    def test_four_tools_make_three_copies(self) -> None:
        code, out = self.install()
        self.assertEqual(0, code, out)
        made = sorted(p.relative_to(self.home).as_posix() for p in self.home.rglob("game-planner"))
        self.assertEqual(sorted(USER_COPIES), made)
        self.assertIn("(codex, gemini): installed", out)
        sources = install_user.source_files(REPO_ROOT)
        for rel in USER_COPIES:
            copy = self.home / rel
            self.assertEqual(sorted([*sources, "install.json"]), sorted(snapshot(copy)))
            self.assertTrue((copy / "scripts" / "status.py").is_file())
            self.assertEqual(20, len(list((copy / "stages").glob("*.md"))))
        self.assertNotIn("Warning", out)

    def test_install_record(self) -> None:
        code, out = self.install()
        self.assertEqual(0, code, out)
        record = json.loads((self.home / USER_COPIES[1] / "install.json").read_text(encoding="utf-8"))
        self.assertEqual("game-planner", record["skill"])
        self.assertEqual(plugin_version(), record["game_planner_version"])
        self.assertEqual(str(REPO_ROOT.resolve()), record["source_repo"])
        self.assertEqual({"commit", "dirty"}, set(record["source"]))
        self.assertRegex(record["installed_at"], r"^\d{4}-\d{2}-\d{2}T")
        self.assertIn("hash_method", record)
        sources = install_user.source_files(REPO_ROOT)
        self.assertEqual({rel: content_hash(data) for rel, data in sources.items()}, record["files"])
        self.assertNotIn("install.json", record["files"])

    def test_second_run_changes_nothing(self) -> None:
        self.assertEqual(0, self.install()[0])
        before = snapshot(self.home)
        code, out = self.install()
        self.assertEqual(0, code, out)
        self.assertEqual(before, snapshot(self.home))
        self.assertEqual(3, out.count("up to date ("))

    def test_edited_file_is_refused_unless_forced(self) -> None:
        self.assertEqual(0, self.install()[0])
        copy = self.home / USER_COPIES[1]
        stage = copy / "stages" / "13.md"
        original = stage.read_bytes()
        stage.write_text("손으로 고친 단계 문서\n", encoding="utf-8")
        (copy / "VERSION").unlink()
        code, out = self.install()
        self.assertEqual(1, code, out)
        self.assertIn("REFUSED", out)
        self.assertIn("stages/13.md", out)
        self.assertEqual("손으로 고친 단계 문서\n", stage.read_text(encoding="utf-8"))
        self.assertFalse((copy / "VERSION").exists(), "a refused copy is not touched at all")
        self.assertEqual(2, out.count("up to date ("), "the other copies are still handled")
        code, out = self.install("--force")
        self.assertEqual(0, code, out)
        self.assertIn("overwrote edited stages/13.md", out)
        self.assertEqual(original, stage.read_bytes())
        self.assertTrue((copy / "VERSION").is_file())

    def test_folder_without_record_is_refused_unless_forced(self) -> None:
        foreign = self.home / ".claude" / "skills" / "game-planner"
        foreign.mkdir(parents=True)
        (foreign / "SKILL.md").write_text("someone else's skill\n", encoding="utf-8")
        code, out = self.install()
        self.assertEqual(1, code, out)
        self.assertIn("has no install.json", out)
        self.assertEqual(["SKILL.md"], list(snapshot(foreign)))
        self.assertTrue((self.home / USER_COPIES[0] / "install.json").is_file())
        code, out = self.install("--force")
        self.assertEqual(0, code, out)
        self.assertTrue((foreign / "install.json").is_file())
        self.assertIn("name: game-planner", (foreign / "SKILL.md").read_text(encoding="utf-8"))

    def test_files_gone_from_source_are_removed_only_when_untouched(self) -> None:
        self.assertEqual(0, self.install()[0])
        copy = self.home / USER_COPIES[0]
        record_path = copy / "install.json"
        record = json.loads(record_path.read_text(encoding="utf-8"))
        (copy / "stages" / "old").mkdir()
        (copy / "stages" / "old" / "gone.md").write_text("old stage\n", encoding="utf-8")
        (copy / "edited-gone.md").write_text("changed\n", encoding="utf-8")
        (copy / "notes.md").write_text("my own notes\n", encoding="utf-8")
        record["files"]["stages/old/gone.md"] = content_hash("old stage\n")
        record["files"]["edited-gone.md"] = content_hash("original\n")
        record_path.write_text(json.dumps(record), encoding="utf-8")

        code, out = self.install()
        self.assertEqual(1, code, out)
        self.assertIn("edited-gone.md", out)
        self.assertTrue((copy / "stages" / "old" / "gone.md").exists())

        code, out = self.install("--force")
        self.assertEqual(0, code, out)
        self.assertIn("removed stages/old/gone.md", out)
        self.assertIn("kept edited-gone.md", out)
        self.assertFalse((copy / "stages" / "old").exists())
        self.assertTrue((copy / "edited-gone.md").exists())
        self.assertTrue((copy / "notes.md").exists())
        new_record = json.loads(record_path.read_text(encoding="utf-8"))
        self.assertNotIn("stages/old/gone.md", new_record["files"])

        (copy / "edited-gone.md").unlink()
        record = json.loads(record_path.read_text(encoding="utf-8"))
        record["files"]["stages/old.md"] = content_hash("old\n")
        record_path.write_text(json.dumps(record), encoding="utf-8")
        (copy / "stages" / "old.md").write_text("old\n", encoding="utf-8")
        code, out = self.install()
        self.assertEqual(0, code, out)
        self.assertFalse((copy / "stages" / "old.md").exists())
        self.assertTrue((copy / "notes.md").exists())

    def test_different_versions_are_reported(self) -> None:
        self.assertEqual(0, self.install()[0])
        record_path = self.home / USER_COPIES[2] / "install.json"
        record = json.loads(record_path.read_text(encoding="utf-8"))
        record["game_planner_version"] = "0.0.1"
        record_path.write_text(json.dumps(record), encoding="utf-8")
        before = snapshot(self.home)
        code, out = run("--status", "--home", str(self.home))
        self.assertEqual(0, code, out)
        self.assertEqual(before, snapshot(self.home), "--status writes nothing")
        self.assertIn("(antigravity): 0.0.1", out)
        self.assertIn("Warning: installed copies have different versions", out)

    def test_status_lists_missing_copies(self) -> None:
        code, out = run("--agents", "claude", "--home", str(self.home))
        self.assertEqual(0, code, out)
        self.assertIn("(codex, gemini): not installed", out)
        self.assertIn(f"(claude): {plugin_version()}", out)
        self.assertNotIn("Warning", out)

    def test_dry_run_writes_nothing(self) -> None:
        code, out = self.install("--dry-run")
        self.assertEqual(0, code, out)
        self.assertIn("would install", out)
        self.assertFalse(self.home.exists())
        self.assertEqual(0, self.install()[0])
        stage = self.home / USER_COPIES[0] / "stages" / "02.md"
        stage.write_text("edited\n", encoding="utf-8")
        before = snapshot(self.home)
        code, out = self.install("--dry-run", "--force")
        self.assertEqual(0, code, out)
        self.assertIn("overwrite edited stages/02.md", out)
        self.assertEqual(before, snapshot(self.home))

    def test_project_scope(self) -> None:
        project = self.temp / "게임"
        project.mkdir()
        code, out = run("--agents", "codex,claude", "--home", str(self.home), "--project", str(project))
        self.assertEqual(0, code, out)
        self.assertTrue((project / ".agents/skills/game-planner/SKILL.md").is_file())
        self.assertTrue((project / ".claude/skills/game-planner/SKILL.md").is_file())
        self.assertFalse(self.home.exists())
        self.assertIn("Project-scope copies", out)

    def test_bad_arguments_exit_2(self) -> None:
        code, out = run("--agents", "nope", "--home", str(self.home))
        self.assertEqual(2, code, out)
        code, out = run("--home", str(self.home), "--project", str(self.temp / "missing"))
        self.assertEqual(2, code, out)
        self.assertFalse(self.home.exists())

    def age_copy(self, copy: Path) -> None:
        """Make a copy look like an older install: one file and the record's version differ."""
        record_path = copy / "install.json"
        record = json.loads(record_path.read_text(encoding="utf-8"))
        (copy / "VERSION").write_text("0.0.1\n", encoding="utf-8")
        record["files"]["VERSION"] = content_hash("0.0.1\n")
        record["game_planner_version"] = "0.0.1"
        record_path.write_text(json.dumps(record), encoding="utf-8")

    def test_update_refreshes_only_installed_copies(self) -> None:
        self.assertEqual(0, run("--agents", "claude", "--home", str(self.home))[0])
        claude = self.home / USER_COPIES[1]
        self.age_copy(claude)
        foreign = self.home / USER_COPIES[2]
        foreign.mkdir(parents=True)
        (foreign / "SKILL.md").write_text("other\n", encoding="utf-8")

        before = snapshot(self.home)
        code, out = run("--update", "--dry-run", "--home", str(self.home))
        self.assertEqual(0, code, out)
        self.assertIn("write VERSION", out)
        self.assertEqual(before, snapshot(self.home))

        code, out = run("--update", "--home", str(self.home))
        self.assertEqual(0, code, out)
        self.assertIn(f"Skipping {foreign}", out)
        self.assertIn(f"updated to {plugin_version()}", out)
        self.assertEqual(plugin_version() + "\n", (claude / "VERSION").read_text(encoding="utf-8"))
        record = json.loads((claude / "install.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin_version(), record["game_planner_version"])
        self.assertFalse((self.home / USER_COPIES[0]).exists(), "--update installs nothing new")
        self.assertEqual(["SKILL.md"], list(snapshot(foreign)))

    def test_update_keeps_the_edit_rules(self) -> None:
        self.assertEqual(0, self.install()[0])
        stage = self.home / USER_COPIES[0] / "stages" / "05.md"
        stage.write_text("edited\n", encoding="utf-8")
        code, out = run("--update", "--home", str(self.home))
        self.assertEqual(1, code, out)
        self.assertIn("REFUSED", out)
        self.assertEqual("edited\n", stage.read_text(encoding="utf-8"))
        code, out = run("--update", "--force", "--home", str(self.home))
        self.assertEqual(0, code, out)
        self.assertNotEqual("edited\n", stage.read_text(encoding="utf-8"))

    def test_update_arguments_and_nothing_to_update(self) -> None:
        code, out = run("--update", "--agents", "codex", "--home", str(self.home))
        self.assertEqual(2, code, out)
        code, out = run("--update", "--home", str(self.home))
        self.assertEqual(1, code, out)
        self.assertIn("No installed copies to update", out)
        self.assertFalse(self.home.exists())

    def test_update_in_project_scope(self) -> None:
        project = self.temp / "game"
        project.mkdir()
        self.assertEqual(0, run("--agents", "claude", "--home", str(self.home), "--project", str(project))[0])
        copy = project / ".claude/skills/game-planner"
        self.age_copy(copy)
        code, out = run("--update", "--home", str(self.home), "--project", str(project))
        self.assertEqual(0, code, out)
        self.assertEqual(plugin_version() + "\n", (copy / "VERSION").read_text(encoding="utf-8"))
        self.assertFalse((project / ".agents").exists())
        self.assertFalse(self.home.exists())

    def test_version_warning_points_to_update(self) -> None:
        self.assertEqual(0, self.install()[0])
        self.age_copy(self.home / USER_COPIES[0])
        code, out = run("--status", "--home", str(self.home))
        self.assertIn("install_user.py --update", out)

    def test_out_of_date_entry_is_not_installed(self) -> None:
        repo = self.temp / "repo"
        copy_inputs(repo)
        stage = repo / generate.ENTRY_STAGES / "13.md"
        stage.write_text("stale\n", encoding="utf-8")
        code, out = run("--repo", str(repo), "--home", str(self.home))
        self.assertEqual(1, code, out)
        self.assertIn("differs: entry/game-planner/stages/13.md", out)
        self.assertIn("generate.py all", out)
        self.assertFalse(self.home.exists())


if __name__ == "__main__":
    unittest.main()
