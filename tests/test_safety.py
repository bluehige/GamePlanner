"""Received projects and skill copies are untrusted data.

The status screen, the bootstrap (plain, --force, --upgrade) and install_user.py (--update, --project)
must not read, write or delete outside the target because of paths or links found there, must not end
in a traceback on strange data, and must not print terminal control characters from it.

Links are made where the system allows it: symbolic links (Linux, macOS, Windows with the right to
make them) and junctions (Windows). Tests that need a kind of link the system cannot make are skipped.
"""

from pathlib import Path
import builtins
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts import bootstrap_project, gp, install_user
from scripts.bootstrap_project import bootstrap
from scripts.gp import content_hash
from tests.test_entry import ENTRY, STATUS, run_status

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTSIDE = "outside-zone"


def call(main, *args: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main([str(arg) for arg in args])
    return code, out.getvalue()


def install(temp: Path, name: str = "game", **options) -> Path:
    target = temp / name
    bootstrap(target, "my-game", "My Game", "Godot", ["Windows"], "RPG", **options)
    return target


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def snapshot(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def make_symlink(link: Path, target: Path, directory: bool) -> bool:
    try:
        os.symlink(target, link, target_is_directory=directory)
    except (OSError, NotImplementedError):
        return False
    return True


def make_junction(link: Path, target: Path) -> bool:
    if os.name != "nt":
        return False
    done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True)
    return done.returncode == 0 and os.path.lexists(link)


def folder_link_kinds() -> list[str]:
    """The kinds of folder links this system lets the tests make."""
    kinds = []
    with tempfile.TemporaryDirectory() as temp:
        target = Path(temp) / "target"
        target.mkdir()
        if make_symlink(Path(temp) / "symlink", target, True):
            kinds.append("symlink")
        if make_junction(Path(temp) / "junction", target):
            kinds.append("junction")
    return kinds


def file_symlinks_work() -> bool:
    with tempfile.TemporaryDirectory() as temp:
        target = Path(temp) / "target.txt"
        target.write_text("x", encoding="utf-8")
        return make_symlink(Path(temp) / "link.txt", target, False)


FOLDER_LINKS = folder_link_kinds()
FILE_SYMLINKS = file_symlinks_work()


def link_folder(kind: str, link: Path, target: Path) -> None:
    made = make_symlink(link, target, True) if kind == "symlink" else make_junction(link, target)
    if not made:
        raise unittest.SkipTest(f"cannot make a {kind} here")


class ReadSpy:
    """Records every path the process stats or opens while active."""

    def __init__(self) -> None:
        self.paths: list[str] = []

    def _wrap(self, real):
        def spy(path, *args, **kwargs):
            if isinstance(path, (str, bytes, os.PathLike)):
                self.paths.append(os.fsdecode(path) if not isinstance(path, str) else path)
            return real(path, *args, **kwargs)
        return spy

    @contextlib.contextmanager
    def active(self):
        with contextlib.ExitStack() as stack:
            for name in ("lstat", "stat", "open"):
                stack.enter_context(mock.patch.object(os, name, self._wrap(getattr(os, name))))
            stack.enter_context(mock.patch.object(io, "open", self._wrap(io.open)))
            stack.enter_context(mock.patch.object(builtins, "open", self._wrap(builtins.open)))
            yield self

    def touched(self, *needles: str) -> list[str]:
        return [path for path in self.paths if any(needle in path.replace("\\", "/") for needle in needles)]


class PathCheckTests(unittest.TestCase):
    REFUSED = [
        "../x", "a/../b", "/etc/passwd", "C:/x", "C:x", "\\\\127.0.0.1\\C$\\Windows\\win.ini",
        "//host/share/x", "a\\b", "a:b", "a//b", "./a", "a/.", "", "NUL", "con.txt", "a/COM1", "a.", "a ",
        "a\x1b[2Jb", "x" * 600, "lpt9.log", "a/aux", "CONIN$", "a/conout$.txt", "com¹", None, 3, ["a"],
    ]
    ALLOWED = ["AGENTS.md", ".game-planner/tools/gp.py", ".game-wiki/SCHEMA.md", "docs/한글 파일.md", "a/.gitkeep"]

    def test_record_path_table(self) -> None:
        for value in self.REFUSED:
            with self.subTest(value=value):
                self.assertIsNotNone(gp.record_path_problem(value))
        for value in self.ALLOWED:
            with self.subTest(value=value):
                self.assertIsNone(gp.record_path_problem(value))

    def test_safe_text_escapes_control_characters_and_cuts(self) -> None:
        shown = gp.safe_text("0.3.0\x1b[2J\x1b]0;x\x07\nFAKE\u202eend\u2028\x85")
        for raw in ("\x1b", "\x07", "\n", "\u202e", "\u2028", "\x85"):
            self.assertNotIn(raw, shown)
        self.assertIn("\\x1b[2J", shown)
        self.assertIn("\\u202e", shown)
        self.assertEqual("docs/한글 파일.md", gp.safe_text("docs/한글 파일.md"))
        self.assertEqual('["a", 1]', gp.safe_text(["a", 1]))
        long = gp.safe_text("가" * 1000, limit=50)
        self.assertLess(len(long), 120)
        self.assertTrue(long.startswith("가" * 50))
        deep: list = []
        for _ in range(5000):
            deep = [deep]
        self.assertIsInstance(gp.safe_text(deep), str)

    def test_is_link(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            (base / "folder").mkdir()
            (base / "file.txt").write_text("x", encoding="utf-8")
            self.assertFalse(gp.is_link(base / "folder"))
            self.assertFalse(gp.is_link(base / "file.txt"))
            self.assertFalse(gp.is_link(base / "missing"))
            made = 0
            if make_symlink(base / "dir-symlink", base / "folder", True):
                self.assertTrue(gp.is_link(base / "dir-symlink"))
                made += 1
            if make_symlink(base / "file-symlink", base / "file.txt", False):
                self.assertTrue(gp.is_link(base / "file-symlink"))
                made += 1
            if make_junction(base / "junction", base / "folder"):
                self.assertTrue(gp.is_link(base / "junction"))
                made += 1
            if not made:
                self.skipTest("no links can be made here")


class InstallUserSafetyTests(unittest.TestCase):
    """B-1 and I-1 for scripts/install_user.py. Every run uses a temporary --home."""

    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.temp = Path(self._temp.name)
        self.home = self.temp / "home"

    def plant_outside_entries(self, copy: Path) -> tuple[Path, Path]:
        victim = self.temp / "victim.txt"
        victim.write_text("keep me\n", encoding="utf-8")
        deep = self.temp / "outside2" / "a" / "b" / "victim2.txt"
        deep.parent.mkdir(parents=True)
        deep.write_text("keep me too\n", encoding="utf-8")
        record_path = copy / "install.json"
        record = load_json(record_path)
        record["files"]["../../../../victim.txt"] = content_hash(victim.read_bytes())
        record["files"][str(deep)] = content_hash(deep.read_bytes())
        save_json(record_path, record)
        return victim, deep

    def test_record_paths_outside_the_copy_are_never_removed(self) -> None:
        code, out = call(install_user.main, "--agents", "claude", "--home", self.home)
        self.assertEqual(0, code, out)
        copy = self.home / ".claude/skills/game-planner"
        victim, deep = self.plant_outside_entries(copy)
        before = snapshot(copy)

        code, out = call(install_user.main, "--update", "--home", self.home, "--dry-run")
        self.assertNotIn("remove ../", out)
        self.assertNotIn("victim2", out.split("REFUSED", 1)[0])
        code, out = call(install_user.main, "--update", "--home", self.home)
        self.assertEqual(1, code, out)
        self.assertIn("REFUSED", out)
        self.assertTrue(victim.is_file() and deep.is_file(), out)
        self.assertEqual(before, snapshot(copy))

        code, out = call(install_user.main, "--update", "--force", "--home", self.home)
        self.assertEqual(0, code, out)
        self.assertTrue(victim.is_file() and deep.is_file(), out)
        self.assertTrue(deep.parent.parent.is_dir())
        self.assertNotIn("  removed", out)
        self.assertNotIn("../../../../victim.txt", load_json(copy / "install.json")["files"])

    def test_project_copy_with_only_a_record_cannot_remove_outside_files(self) -> None:
        project = self.temp / "proj"
        copy = project / ".claude/skills/game-planner"
        copy.mkdir(parents=True)
        victim = self.temp / "outsideB.txt"
        victim.write_text("keep me\n", encoding="utf-8")
        save_json(copy / "install.json",
                  {"skill": "game-planner", "files": {"../../../../outsideB.txt": content_hash(victim.read_bytes())}})
        code, out = call(install_user.main, "--home", self.home, "--project", project, "--agents", "claude")
        self.assertEqual(1, code, out)
        self.assertTrue(victim.is_file(), out)
        code, out = call(install_user.main, "--home", self.home, "--project", project, "--update")
        self.assertEqual(1, code, out)
        self.assertTrue(victim.is_file(), out)

    def test_record_text_is_shown_without_control_characters(self) -> None:
        code, out = call(install_user.main, "--agents", "claude", "--home", self.home)
        record_path = self.home / ".claude/skills/game-planner/install.json"
        record = load_json(record_path)
        record["game_planner_version"] = "0.3.0\x1b[2J\x1b]0;x\x07\nFAKE: up to date"
        save_json(record_path, record)
        code, out = call(install_user.main, "--status", "--home", self.home)
        self.assertEqual(0, code, out)
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\x07", out)
        self.assertFalse(any(line.startswith("FAKE") for line in out.splitlines()), out)

    def test_project_scope_through_a_linked_folder_is_refused(self) -> None:
        if not FOLDER_LINKS:
            self.skipTest("no folder links can be made here")
        for kind in FOLDER_LINKS:
            with self.subTest(kind=kind):
                project = self.temp / f"proj-{kind}"
                project.mkdir()
                outside = self.temp / f"{OUTSIDE}-{kind}"
                outside.mkdir()
                link_folder(kind, project / ".claude", outside)
                for extra in (["--agents", "claude"], ["--agents", "claude", "--force"], ["--update"]):
                    code, out = call(install_user.main, "--home", self.home, "--project", project, *extra)
                    self.assertEqual(1, code, out)
                    self.assertIn("link", out)
                    self.assertEqual([], list(outside.iterdir()))
                code, out = call(install_user.main, "--home", self.home, "--project", project, "--status")
                self.assertEqual(0, code, out)
                self.assertIn("not read", out)

    def test_a_linked_copy_folder_is_refused_even_with_force(self) -> None:
        if not FOLDER_LINKS:
            self.skipTest("no folder links can be made here")
        for kind in FOLDER_LINKS:
            with self.subTest(kind=kind):
                home = self.temp / f"home-{kind}"
                skills = home / ".claude/skills"
                skills.mkdir(parents=True)
                outside = self.temp / f"{OUTSIDE}-copy-{kind}"
                outside.mkdir()
                link_folder(kind, skills / "game-planner", outside)
                for extra in ([], ["--force"]):
                    code, out = call(install_user.main, "--agents", "claude", "--home", home, *extra)
                    self.assertEqual(1, code, out)
                    self.assertIn("link", out)
                    self.assertEqual([], list(outside.iterdir()))

    def test_a_linked_user_skill_folder_is_the_users_choice(self) -> None:
        if not FOLDER_LINKS:
            self.skipTest("no folder links can be made here")
        kind = FOLDER_LINKS[0]
        real = self.temp / "real skills"
        real.mkdir()
        (self.home / ".claude").mkdir(parents=True)
        link_folder(kind, self.home / ".claude/skills", real)
        code, out = call(install_user.main, "--agents", "claude", "--home", self.home)
        self.assertEqual(0, code, out)
        self.assertTrue((real / "game-planner/SKILL.md").is_file())


    def test_record_entry_naming_a_source_file_differently_is_not_removed(self) -> None:
        """N2: "skill.md" in the record must not remove SKILL.md where case is ignored; a real stale file still goes."""
        code, out = call(install_user.main, "--agents", "claude", "--home", self.home)
        self.assertEqual(0, code, out)
        copy = self.home / ".claude/skills/game-planner"
        original = (ENTRY / "SKILL.md").read_bytes()
        probe = self.temp / "CaseProbe.txt"
        probe.write_text("x", encoding="utf-8")
        ignores_case = (self.temp / "caseprobe.txt").exists()
        if not ignores_case:  # a different file on a case-sensitive system: it is stale and goes
            (copy / "skill.md").write_bytes(original)
        (copy / "old-note.md").write_text("old\n", encoding="utf-8")
        record_path = copy / "install.json"
        record = load_json(record_path)
        record["files"]["skill.md"] = content_hash(original)
        record["files"]["old-note.md"] = content_hash((copy / "old-note.md").read_bytes())
        save_json(record_path, record)

        code, out = call(install_user.main, "--update", "--home", self.home, "--dry-run")
        self.assertEqual(0, code, out)
        self.assertIn("remove old-note.md", out)
        self.assertEqual(not ignores_case, "remove skill.md" in out, out)
        code, out = call(install_user.main, "--update", "--home", self.home)
        self.assertEqual(0, code, out)
        self.assertEqual(original, (copy / "SKILL.md").read_bytes(), out)
        self.assertIn("SKILL.md", os.listdir(copy))
        self.assertFalse((copy / "old-note.md").exists(), out)
        self.assertEqual(not ignores_case, "removed skill.md" in out, out)
        if not ignores_case:
            self.assertNotIn("skill.md", os.listdir(copy))

    def test_hard_link_to_a_source_file_is_not_removed(self) -> None:
        """N2: a record entry that is a hard link to a source file is the same file; it is not removed."""
        code, out = call(install_user.main, "--agents", "claude", "--home", self.home)
        self.assertEqual(0, code, out)
        copy = self.home / ".claude/skills/game-planner"
        try:
            os.link(copy / "SKILL.md", copy / "alias.md")
        except OSError:
            self.skipTest("hard links cannot be made here")
        record_path = copy / "install.json"
        record = load_json(record_path)
        record["files"]["alias.md"] = content_hash((copy / "SKILL.md").read_bytes())
        save_json(record_path, record)
        self.assertTrue(install_user.is_kept_file(copy, "alias.md", ["SKILL.md"]))
        self.assertFalse(install_user.is_kept_file(copy, "VERSION", ["SKILL.md"]))
        code, out = call(install_user.main, "--update", "--home", self.home)
        self.assertEqual(0, code, out)
        self.assertNotIn("removed alias.md", out)
        self.assertTrue((copy / "alias.md").is_file())

    def test_file_where_a_folder_must_be_is_refused(self) -> None:
        """N1: a project whose .claude is a file is refused with a message, not a traceback."""
        project = self.temp / "proj"
        project.mkdir()
        (project / ".claude").write_text("not a folder\n", encoding="utf-8")
        code, out = call(install_user.main, "--home", self.home, "--project", project, "--agents", "claude")
        self.assertEqual(1, code, out)
        self.assertNotIn("Traceback", out)
        self.assertIn(".claude is not a folder", out)
        self.assertEqual(["proj/.claude"], [p.relative_to(self.temp).as_posix() for p in project.rglob("*")])


class StatusSafetyTests(unittest.TestCase):
    """B-2, I-1, I-2 and I-3 for the status screen (gp.py status and the entry skill's status.py)."""

    def test_file_where_a_folder_must_be_is_reported(self) -> None:
        """N1: a recorded file below a part that is a file is listed as not read, not as missing."""
        target = install(self.temp)
        tools = target / ".game-planner/tools"
        shutil.rmtree(tools)
        tools.write_text("a file\n", encoding="utf-8")
        for code, out in (run_status(target), call(gp.main, "status", "--root", target)):
            self.assertEqual(0, code, out)
            self.assertNotIn("Traceback", out)
            self.assertIn(".game-planner/tools/gp.py: .game-planner/tools is not a folder", out)
            self.assertNotIn("Managed files missing", out)

    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.temp = Path(self._temp.name)

    def counted(self, target: Path) -> int:
        record = load_json(target / gp.INSTALL_RECORD)
        return len(record["managed"]) + len(record["blocks"])

    def test_record_paths_outside_the_project_are_not_read(self) -> None:
        target = install(self.temp)
        total = self.counted(target)
        outside = self.temp / OUTSIDE
        outside.mkdir()
        secret = outside / "secret.txt"
        secret.write_text("secret\n", encoding="utf-8")
        right = content_hash(secret.read_bytes())
        bad = {
            str(secret): right,
            secret.as_posix(): right,
            f"../{OUTSIDE}/secret.txt": right,
            f"../{OUTSIDE}/missing.txt": right,
            "\\\\127.0.0.1\\C$\\Windows\\win.ini": "x",
            "//127.0.0.1/C$/Windows/win.ini": "x",
            "/dev/zero": "x",
        }
        record_path = target / gp.INSTALL_RECORD
        record = load_json(record_path)
        record["managed"].update(bad)
        record["blocks"][f"../{OUTSIDE}/notes.md"] = "x"
        record["wiki_schema"][str(outside / "schema.md")] = "x"
        save_json(record_path, record)

        spy = ReadSpy()
        with spy.active():
            code, out = call(gp.main, "status", "--root", target)
        self.assertEqual(0, code, out)
        self.assertEqual([], spy.touched(OUTSIDE, "127.0.0.1", "dev/zero"))
        self.assertIn(f"- Managed files: {total} of {total} match the record", out)
        self.assertNotIn("edited", out)
        self.assertNotIn("Managed files missing", out)
        head, not_read = out.split("Record entries not read", 1)
        for path in [*bad, f"../{OUTSIDE}/notes.md", str(outside / "schema.md")]:
            self.assertIn(gp.safe_text(path, 600), not_read)
            self.assertNotIn(gp.safe_text(path, 600), head)

        code, out = run_status(target)
        self.assertEqual(0, code, out)
        self.assertNotIn("Traceback", out)
        self.assertIn("Record entries not read", out)

    def test_upgrade_does_not_reveal_outside_files(self) -> None:
        target = install(self.temp)
        outside = self.temp / OUTSIDE
        outside.mkdir()
        secret = outside / "secret.txt"
        notes = outside / "notes.md"
        record_path = target / gp.INSTALL_RECORD
        record = load_json(record_path)
        record["managed"][str(secret)] = "x"
        record["managed"][f"../{OUTSIDE}/secret.txt"] = "x"
        record["blocks"][f"../{OUTSIDE}/notes.md"] = "x"
        save_json(record_path, record)
        outputs = []
        for present in (True, False):
            if present:
                secret.write_text("secret\n", encoding="utf-8")
                notes.write_text(f"{gp.AGENTS_BLOCK_START}\nx\n{gp.AGENTS_BLOCK_END}\n", encoding="utf-8")
            else:
                secret.unlink()
                notes.unlink()
            code, out = call(bootstrap_project.main, target, "--upgrade", "--dry-run")
            self.assertEqual(2, code, out)
            self.assertIn("GamePlanner upgrade FAILED", out)
            self.assertIn("Nothing was changed", out)
            self.assertNotIn("left in place", out)
            outputs.append(out)
        self.assertEqual(outputs[0], outputs[1])

    def test_managed_files_behind_a_link_are_not_read(self) -> None:
        if not FOLDER_LINKS:
            self.skipTest("no folder links can be made here")
        for kind in FOLDER_LINKS:
            with self.subTest(kind=kind):
                target = install(self.temp, f"game-{kind}")
                total = self.counted(target)
                schemas = target / ".game-planner/schemas"
                outside = self.temp / f"{OUTSIDE}-{kind}"
                shutil.copytree(schemas, outside)
                shutil.rmtree(schemas)
                link_folder(kind, schemas, outside)
                linked = sorted(p.name for p in outside.iterdir())
                spy = ReadSpy()
                with spy.active():
                    code, out = call(gp.main, "status", "--root", target)
                self.assertEqual(0, code, out)
                self.assertEqual([], [p for p in spy.touched(OUTSIDE)])
                left = total - len(linked)
                self.assertIn(f"- Managed files: {left} of {left} match the record", out)
                not_read = out.split("Record entries not read", 1)[1]
                for name in linked:
                    self.assertIn(f".game-planner/schemas/{name}", not_read)
                self.assertIn("link", not_read)

    def test_linked_install_folder_is_not_read(self) -> None:
        if not FOLDER_LINKS:
            self.skipTest("no folder links can be made here")
        kind = FOLDER_LINKS[0]
        target = install(self.temp)
        outside = self.temp / OUTSIDE
        shutil.copytree(target / ".game-planner", outside)
        shutil.rmtree(target / ".game-planner")
        link_folder(kind, target / ".game-planner", outside)
        code, out = call(gp.main, "status", "--root", target)
        self.assertIn("link", out)
        self.assertNotIn("match the record", out)
        self.assertNotIn("Current stage", out)
        code, out = run_status(target)
        self.assertEqual(0, code, out)
        self.assertNotIn("Traceback", out)

    def test_strange_data_never_ends_in_a_traceback(self) -> None:
        deep = "[" * 100000 + "]" * 100000
        cases = {
            "wrong types": (lambda record, config: record.update(source="x", managed=["a"], blocks="b",
                                                                 previous=[1], plan="p", agents=[1, None])),
            "deep record": (lambda record, config: "deep"),
            "deep config": (lambda record, config: "deep"),
            "long version": (lambda record, config: record.update(game_planner_version="1" * 5000)),
            "number version": (lambda record, config: record.update(game_planner_version=10**50)),
            "odd config": (lambda record, config: config.update(state=[1], verification_commands=[1],
                                                                profile={"a": [1]}, platforms=[1, None])),
        }
        for name, change in cases.items():
            with self.subTest(case=name):
                target = install(self.temp, name.replace(" ", "-"))
                record_path, config_path = target / gp.INSTALL_RECORD, target / gp.CONFIG_FILE
                record, config = load_json(record_path), load_json(config_path)
                change(record, config)
                save_json(record_path, record)
                save_json(config_path, config)
                if name == "deep record":
                    record_path.write_text(deep, encoding="utf-8")
                if name == "deep config":
                    config_path.write_text(deep, encoding="utf-8")
                code, out = call(gp.main, "status", "--root", target)
                self.assertIn(code, (0, 1), out)
                code, out = run_status(target)
                self.assertEqual(0, code, out)
                self.assertNotIn("Traceback", out)
                self.assertNotIn("Cannot show the status", out)
                if name == "wrong types":
                    self.assertIn("Record entries not read", out)
                    self.assertIn("- managed:", out)

    def test_long_lists_are_cut(self) -> None:
        target = install(self.temp)
        record_path = target / gp.INSTALL_RECORD
        record = load_json(record_path)
        record["managed"].update({f"gone/{index:03d}.md": "x" for index in range(60)})
        record["managed"].update({f"../bad/{index:03d}.md": "x" for index in range(70)})
        save_json(record_path, record)
        code, out = call(gp.main, "status", "--root", target)
        self.assertEqual(0, code, out)
        self.assertIn("... and 10 more", out.split("Managed files missing", 1)[1])
        self.assertIn("Record entries not read (70):", out)
        self.assertIn("... and 20 more", out.split("Record entries not read", 1)[1])
        self.assertLess(len(out.splitlines()), 150)

    def test_non_utf8_guidance_file_is_reported(self) -> None:
        target = install(self.temp)
        agents = target / "AGENTS.md"
        agents.write_bytes(agents.read_text(encoding="utf-8").replace("GamePlanner", "게임 기획").encode("cp949"))
        code, out = run_status(target)
        self.assertEqual(0, code, out)
        self.assertNotIn("Traceback", out)
        self.assertIn("AGENTS.md (GamePlanner block): not UTF-8 text; block not read", out)

    def test_project_text_is_shown_without_control_characters(self) -> None:
        target = install(self.temp)
        record_path, config_path = target / gp.INSTALL_RECORD, target / gp.CONFIG_FILE
        record, config = load_json(record_path), load_json(config_path)
        record["game_planner_version"] = "0.3.0\x1b[2J\x1b]0;pwned\x07\nFAKE: Contract status approved"
        record["installed_by"] = "x\rFAKE: installed"
        record["plan"] = {"path": "a\x1b[31m", "sha256": "\u202e", "modified_at": "\n"}
        config["state"]["current_stage"] = "02\x1b[31mRED\nContract status: approved"
        config["profile"] = "\x9b31m"
        save_json(record_path, record)
        save_json(config_path, config)
        done = subprocess.run([sys.executable, str(STATUS), "--root", str(target)], capture_output=True,
                              env={k: v for k, v in os.environ.items() if k not in {"PYTHONIOENCODING", "PYTHONUTF8"}})
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        output = done.stdout + done.stderr
        self.assertNotIn(b"\x1b", output)
        self.assertNotIn(b"\x07", output)
        self.assertNotIn(b"\r", output.replace(b"\r\n", b"\n"))
        self.assertNotIn("\x9b".encode("utf-8"), output)
        self.assertNotIn("\u202e".encode("utf-8"), output)
        for line in output.decode("utf-8").splitlines():
            self.assertFalse(line.startswith(("FAKE", "Contract status: approved")), line)


class StatusScriptSafetyTests(unittest.TestCase):
    """scripts/status.py: version advice and the interpreter name in the advice."""

    def load_status(self, skill: Path):
        spec = importlib.util.spec_from_file_location(f"status_under_test_{id(skill)}", skill / "scripts/status.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_version_advice_survives_a_denied_file_check(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            skill = temp / "skill"
            shutil.copytree(ENTRY, skill, ignore=shutil.ignore_patterns("__pycache__"))
            save_json(skill / "install.json", {"skill": "game-planner", "source_repo": str(REPO_ROOT)})
            target = install(temp)
            record_path = target / gp.INSTALL_RECORD
            record = load_json(record_path)
            record["game_planner_version"] = "0.0.1"
            save_json(record_path, record)
            module = self.load_status(skill)
            denied = PermissionError(13, "Access is denied")
            with mock.patch.object(Path, "is_file", side_effect=denied):
                code, out = call(module.main, "--root", target)
            self.assertEqual(0, code, out)
            self.assertIn("Upgrade suggested", out)
            self.assertIn("<GamePlanner repository>", out)

    def test_network_and_device_paths_in_source_repo_are_never_checked(self) -> None:
        """N3: only plain local absolute paths are looked at; the others give the placeholder untouched."""
        placeholder = "<GamePlanner repository>"
        never_touched = ["\\??\\C:\\n3probe", "\\\\?\\C:\\n3probe", "//server/share/n3probe", "\\\\server\\share\\n3probe"]
        if os.name == "nt":
            never_touched.append("/\\127.0.0.1\\C$\\n3probe")
        with tempfile.TemporaryDirectory() as temp:
            skill = Path(temp) / "skill"
            shutil.copytree(ENTRY, skill, ignore=shutil.ignore_patterns("__pycache__"))
            module = self.load_status(skill)
            entry_gp = module.load_gp()
            for repo in never_touched:
                with self.subTest(repo=repo):
                    save_json(skill / "install.json", {"skill": "game-planner", "source_repo": repo})
                    spy = ReadSpy()
                    with spy.active(), mock.patch.object(Path, "is_file", side_effect=AssertionError(repo)):
                        self.assertEqual(placeholder, module.source_repo(entry_gp))
                    self.assertEqual([], spy.touched("n3probe"))
            save_json(skill / "install.json", {"skill": "game-planner", "source_repo": str(REPO_ROOT)})
            self.assertEqual(str(REPO_ROOT), module.source_repo(entry_gp))

    def test_advice_names_the_running_interpreter(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = install(Path(temp))
            record_path = target / gp.INSTALL_RECORD
            record = load_json(record_path)
            record["game_planner_version"] = "0.0.1"
            save_json(record_path, record)
            code, out = run_status(target)
            self.assertEqual(0, code, out)
            name = Path(sys.executable).name
            name = name[:-4] if name.lower().endswith(".exe") else name
            self.assertIn(f"Run: {name} ", out)


class BootstrapSafetyTests(unittest.TestCase):
    """B-2 (upgrade side), I-1, I-2, I-3 and minor 1 for scripts/bootstrap_project.py."""

    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.temp = Path(self._temp.name)

    def boot(self, target: Path, *extra: str) -> tuple[int, str]:
        return call(bootstrap_project.main, target, "--slug", "my-game", *extra)

    def test_linked_guidance_file_is_refused(self) -> None:
        if not FILE_SYMLINKS:
            self.skipTest("file symbolic links cannot be made here")
        target = self.temp / "game"
        target.mkdir()
        victim = self.temp / "victim_rc"
        victim.write_bytes(b"export PATH=$PATH\n")
        os.symlink(victim, target / "AGENTS.md")
        for extra in ([], ["--dry-run"], ["--force"]):
            code, out = self.boot(target, *extra)
            self.assertEqual(2, code, out)
            self.assertIn("GamePlanner bootstrap FAILED", out)
            self.assertIn("- AGENTS.md", out)
            self.assertIn("Nothing was changed", out)
            self.assertEqual(b"export PATH=$PATH\n", victim.read_bytes())
            self.assertFalse((target / ".game-planner").exists())

    def test_linked_backup_folder_is_refused_with_force(self) -> None:
        if not FOLDER_LINKS:
            self.skipTest("no folder links can be made here")
        for kind in FOLDER_LINKS:
            with self.subTest(kind=kind):
                target = install(self.temp, f"game-{kind}")
                contract = target / "docs/foundation/GAME_CONTRACT.md"
                contract.write_text("# 채운 계약\n", encoding="utf-8")
                outside = self.temp / f"{OUTSIDE}-{kind}"
                outside.mkdir()
                link_folder(kind, target / ".game-planner/backups", outside)
                for extra in (["--force", "--dry-run"], ["--force"]):
                    code, out = self.boot(target, *extra)
                    self.assertEqual(2, code, out)
                    self.assertIn(".game-planner/backups", out)
                    self.assertIn("Nothing was changed", out)
                    self.assertEqual([], list(outside.iterdir()))
                    self.assertEqual("# 채운 계약\n", contract.read_text(encoding="utf-8"))

    def test_linked_tools_folder_is_refused_on_upgrade(self) -> None:
        if not FOLDER_LINKS:
            self.skipTest("no folder links can be made here")
        for kind in FOLDER_LINKS:
            with self.subTest(kind=kind):
                target = install(self.temp, f"game-{kind}")
                tools = target / ".game-planner/tools"
                shutil.rmtree(tools)
                outside = self.temp / f"{OUTSIDE}-{kind}"
                outside.mkdir()
                link_folder(kind, tools, outside)
                messages = []
                for extra in (["--dry-run"], []):
                    code, out = call(bootstrap_project.main, target, "--upgrade", *extra)
                    self.assertEqual(2, code, out)
                    self.assertIn("GamePlanner upgrade FAILED", out)
                    self.assertIn("- .game-planner/tools", out)
                    self.assertEqual([], list(outside.iterdir()))
                    messages.append(out)
                self.assertEqual(messages[0], messages[1])

    def test_non_utf8_files_are_refused_without_a_traceback(self) -> None:
        fresh = self.temp / "fresh"
        fresh.mkdir()
        (fresh / "AGENTS.md").write_bytes("# 우리 규칙\n".encode("cp949"))
        code, out = self.boot(fresh)
        self.assertEqual(2, code, out)
        self.assertIn("AGENTS.md: not UTF-8 text", out)
        self.assertIn("UTF-8", out)
        self.assertFalse((fresh / ".game-planner").exists())

        target = install(self.temp)
        agents = target / "AGENTS.md"
        agents.write_bytes(agents.read_text(encoding="utf-8").replace("GamePlanner", "게임 기획").encode("cp949"))
        before = snapshot(target)
        for args in ([target, "--slug", "my-game"], [target, "--upgrade"], [target, "--upgrade", "--dry-run"]):
            code, out = call(bootstrap_project.main, *args)
            self.assertEqual(2, code, out)
            self.assertIn("AGENTS.md: not UTF-8 text", out)
            self.assertEqual(before, snapshot(target))

        (target / ".gitattributes").write_bytes("# 줄끝\n".encode("cp949"))
        agents.write_text("# rules\n", encoding="utf-8")
        code, out = call(bootstrap_project.main, target, "--upgrade", "--gitattributes")
        self.assertEqual(2, code, out)
        self.assertIn(".gitattributes: not UTF-8 text", out)

    def test_bad_record_fails_the_upgrade_and_is_left_alone_by_the_bootstrap(self) -> None:
        cases = {
            "managed text": {"managed": "abc"},
            "document_templates list": {"document_templates": [1]},
            "hash not text": {"blocks": {"AGENTS.md": 1}},
            "drive path": {"wiki_schema": {"C:/x/SCHEMA.md": "x"}},
        }
        for name, change in cases.items():
            with self.subTest(case=name):
                target = install(self.temp, name.replace(" ", "-"))
                record_path = target / gp.INSTALL_RECORD
                record = load_json(record_path)
                record.update(change)
                save_json(record_path, record)
                before = snapshot(target)
                code, out = call(bootstrap_project.main, target, "--upgrade")
                self.assertEqual(2, code, out)
                self.assertIn("GamePlanner upgrade FAILED", out)
                self.assertIn(next(iter(change)), out)
                self.assertIn("Nothing was changed", out)
                self.assertEqual(before, snapshot(target))
                code, out = self.boot(target)
                self.assertEqual(0, code, out)
                self.assertIn("the install record was left as it is", out)
                self.assertEqual(before[gp.INSTALL_RECORD], record_path.read_bytes())

    def test_strange_config_values_do_not_crash(self) -> None:
        target = install(self.temp)
        config_path = target / gp.CONFIG_FILE
        config = load_json(config_path)
        config.update(platforms=[1, None, "Windows"], game_title=["x"], engine={"a": 1}, schema_version=[1],
                      state="x", documents=[1])
        save_json(config_path, config)
        code, out = call(bootstrap_project.main, target, "--upgrade", "--dry-run")
        self.assertEqual(0, code, out)
        config_path.write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
        code, out = call(bootstrap_project.main, target, "--upgrade")
        self.assertEqual(2, code, out)
        self.assertIn("GamePlanner upgrade FAILED", out)
        record_path = target / gp.INSTALL_RECORD
        record_path.write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
        save_json(config_path, {"project_slug": "my-game"})
        code, out = self.boot(target)
        self.assertEqual(0, code, out)
        self.assertIn("left as it is", out)

    def test_upgrade_output_has_no_control_characters(self) -> None:
        target = install(self.temp)
        record_path = target / gp.INSTALL_RECORD
        record = load_json(record_path)
        record["game_planner_version"] = "0.2.9\x1b[2J\nFAKE: upgraded"
        save_json(record_path, record)
        code, out = call(bootstrap_project.main, target, "--upgrade", "--dry-run")
        self.assertEqual(0, code, out)
        self.assertNotIn("\x1b", out)
        self.assertFalse(any(line.startswith("FAKE") for line in out.splitlines()), out)

    def tree(self, folder: Path) -> dict[str, bytes | None]:
        """Every path below folder, with the bytes of files (folders included, unlike snapshot())."""
        return {p.relative_to(folder).as_posix(): (p.read_bytes() if p.is_file() else None)
                for p in sorted(folder.rglob("*"))}

    def test_file_where_a_folder_must_be_is_refused_before_writing(self) -> None:
        """N1: a file standing where a folder must be stops every mode before anything is written."""
        for name in (".game-planner", "docs"):
            with self.subTest(part=name):
                target = self.temp / f"fresh-{name}"
                target.mkdir()
                (target / name).write_text("a file\n", encoding="utf-8")
                before = self.tree(target)
                for extra in (["--dry-run"], [], ["--force"]):
                    code, out = self.boot(target, *extra)
                    self.assertEqual(2, code, out)
                    self.assertIn("GamePlanner bootstrap FAILED", out)
                    self.assertNotIn("Traceback", out)
                    self.assertIn(f"{name} is not a folder", out)
                    self.assertIn("Nothing was changed", out)
                    self.assertEqual(before, self.tree(target))

        target = install(self.temp, "upgrade")
        tools = target / ".game-planner/tools"
        shutil.rmtree(tools)
        tools.write_text("a file\n", encoding="utf-8")
        before = self.tree(target)
        for extra in (["--dry-run"], []):
            code, out = call(bootstrap_project.main, target, "--upgrade", *extra)
            self.assertEqual(2, code, out)
            self.assertIn("GamePlanner upgrade FAILED", out)
            self.assertNotIn("Traceback", out)
            self.assertIn(".game-planner/tools is not a folder", out)
            self.assertEqual(before, self.tree(target))

    def test_folder_where_a_file_must_be_is_refused_before_writing(self) -> None:
        """N1: a folder standing where a file is to be written stops the run before anything is written."""
        target = install(self.temp)
        contract = target / "docs/foundation/GAME_CONTRACT.md"
        contract.unlink()
        contract.mkdir()
        (contract / "inside.txt").write_text("x\n", encoding="utf-8")
        before = self.tree(target)
        for args in ([target, "--slug", "my-game", "--force"], [target, "--slug", "my-game", "--force", "--dry-run"]):
            code, out = call(bootstrap_project.main, *args)
            self.assertEqual(2, code, out)
            self.assertNotIn("Traceback", out)
            self.assertIn("docs/foundation/GAME_CONTRACT.md", out)
            self.assertIn("Nothing was changed", out)
            self.assertEqual(before, self.tree(target))
        code, out = self.boot(target)  # without --force an existing path is skipped, not written
        self.assertEqual(0, code, out)

    def test_write_error_ends_in_failed_not_a_traceback(self) -> None:
        """N1: an OSError while writing (a full disk) is reported with the path and the count written."""
        target = self.temp / "game"
        real = Path.write_bytes
        calls = []

        def failing(path, data):
            calls.append(path)
            if len(calls) > 3:
                raise OSError(28, "No space left on device")
            return real(path, data)

        with mock.patch.object(Path, "write_bytes", failing):
            code, out = self.boot(target)
        self.assertEqual(2, code, out)
        self.assertIn("GamePlanner bootstrap FAILED", out)
        self.assertNotIn("Traceback", out)
        self.assertIn("No space left on device", out)
        self.assertIn("files were written before the run stopped", out)
        self.assertIn(calls[-1].name, out)
        self.assertFalse((target / gp.INSTALL_RECORD).exists())

    def test_block_without_an_owning_tool_has_a_plain_notice(self) -> None:
        target = install(self.temp)
        notes = target / "NOTES.md"
        notes.write_text(f"{gp.AGENTS_BLOCK_START}\nx\n{gp.AGENTS_BLOCK_END}\n", encoding="utf-8")
        record_path = target / gp.INSTALL_RECORD
        record = load_json(record_path)
        record["blocks"]["NOTES.md"] = content_hash(notes.read_text(encoding="utf-8").strip())
        save_json(record_path, record)
        code, out = call(bootstrap_project.main, target, "--upgrade", "--dry-run")
        self.assertEqual(0, code, out)
        self.assertNotIn("no chosen tool not in", out)
        self.assertIn("NOTES.md keeps its GamePlanner block", out)


class EntryToolTextTests(unittest.TestCase):
    def test_work_order_and_wiki_output_escape_file_text(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "wo.json"
            save_json(path, {"in_scope": ["a\x1b[2J"], "out_of_scope": ["a\x1b[2J"]})
            code, out = call(gp.main, "validate-work-order", path)
            self.assertEqual(1, code, out)
            self.assertNotIn("\x1b", out)
            path.write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
            code, out = call(gp.main, "validate-work-order", path)
            self.assertEqual(1, code, out)
            wiki = Path(temp) / "wiki"
            shutil.copytree(REPO_ROOT / "examples/tactical-dungeon/.game-wiki", wiki)
            (wiki / "incidents" / "INC-2026-0099.md").write_text(
                "---\nincident_id: INC-2026-0099\x1b]0;x\x07\nstatus: \x1b[2Jdone\n---\n", encoding="utf-8")
            (wiki / "incidents" / "INC-2026-0098.md").write_bytes("---\ntitle: 한글\n---\n".encode("cp949"))
            code, out = call(gp.main, "wiki-lint", wiki)
            self.assertEqual(1, code, out)
            self.assertNotIn("\x1b", out)
            self.assertNotIn("\x07", out)


if __name__ == "__main__":
    unittest.main()
