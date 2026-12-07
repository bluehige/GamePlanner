"""The entry skill (entry/game-planner/): generated files, SKILL.md shape, and scripts/status.py."""

from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts import generate
from scripts.validate_repository import (
    DESCRIPTION_LIMIT,
    EXPECTED_STAGES,
    frontmatter_keys,
    parse_frontmatter,
    validate_entry_skill,
)
from tests.test_generate import copy_inputs

REPO_ROOT = Path(__file__).resolve().parents[1]
ENTRY = REPO_ROOT / generate.ENTRY_DIR
STATUS = ENTRY / "scripts" / "status.py"
ENV = {key: value for key, value in os.environ.items() if key not in {"PYTHONIOENCODING", "PYTHONUTF8"}}


def generated_region(text: str) -> str:
    return text.split(generate.GENERATED_START, 1)[1].split(generate.GENERATED_END, 1)[0]


class EntryGenerationTests(unittest.TestCase):
    def test_committed_files_match_generated(self) -> None:
        outputs = generate.build(["entry"], REPO_ROOT)
        for rel, content in outputs.items():
            path = REPO_ROOT / rel
            self.assertTrue(path.is_file(), rel)
            if isinstance(content, bytes):
                self.assertEqual(content, path.read_bytes(), rel)
            else:
                self.assertEqual(content, path.read_text(encoding="utf-8").replace("\r\n", "\n"), rel)
        self.assertEqual([], generate.check(["entry"], REPO_ROOT))

    def test_stages_are_twenty_bodies_without_frontmatter(self) -> None:
        stages = sorted(path.name for path in (ENTRY / "stages").glob("*.md"))
        self.assertEqual([f"{stage}.md" for stage in EXPECTED_STAGES], stages)
        for stage, folder in generate.stage_dirs(REPO_ROOT):
            text = (ENTRY / "stages" / f"{stage}.md").read_text(encoding="utf-8")
            first, _, body = text.partition("\n")
            self.assertEqual(
                f"<!-- 생성 파일이다. 원본은 `skills/{folder.name}/SKILL.md`이고 직접 고치지 않는다. -->", first
            )
            self.assertNotIn("\n---\nname:", text)
            self.assertFalse(body.lstrip().startswith("---"), stage)
            source = (folder / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
            self.assertTrue(source.endswith(body.lstrip("\n")), stage)

    def test_gp_copy_matches_source(self) -> None:
        self.assertEqual((REPO_ROOT / generate.GP_SOURCE).read_bytes(), (REPO_ROOT / generate.ENTRY_GP).read_bytes())
        self.assertNotIn(f"{generate.ENTRY_DIR}/scripts", [d for dirs in generate.OWNED_DIRS.values() for d in dirs])

    def test_templates_are_copied_and_version_matches_plugin(self) -> None:
        sources = sorted(p.relative_to(REPO_ROOT / "templates").as_posix()
                         for p in (REPO_ROOT / "templates").rglob("*") if p.is_file())
        copies = sorted(p.relative_to(ENTRY / "templates").as_posix()
                        for p in (ENTRY / "templates").rglob("*") if p.is_file())
        self.assertEqual(sources, copies)
        plugin = json.loads((REPO_ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin["version"] + "\n", (ENTRY / "VERSION").read_text(encoding="utf-8"))

    def test_generated_region_is_router_sections_and_stage_table(self) -> None:
        text = (ENTRY / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
        region = generated_region(text)
        router = (REPO_ROOT / "skills/00-game-production-router/SKILL.md").read_text(encoding="utf-8")
        router = router.replace("\r\n", "\n")
        sections = router[router.index("## 경로표"):router.index("\n## 산출물")].strip("\n")
        self.assertIn(sections, region)
        self.assertIn("## 하드 게이트", region)
        table = region.split("## 단계 대응표", 1)[1]
        for stage, folder in generate.stage_dirs(REPO_ROOT):
            self.assertIn(f"| {stage} | `{folder.name}` | `stages/{stage}.md` |", table)

    def test_skill_frontmatter(self) -> None:
        text = (ENTRY / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(["name", "description"], frontmatter_keys(text))
        meta = parse_frontmatter(text)
        self.assertEqual("game-planner", meta["name"])
        self.assertLessEqual(len(meta["description"]), DESCRIPTION_LIMIT)
        self.assertIn("게임 제작 요청", meta["description"])
        self.assertEqual([], validate_entry_skill(REPO_ROOT))

    def test_stale_files_are_reported_and_removed(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            copy_inputs(root)
            self.assertEqual([], generate.check(["entry"], root))
            (root / generate.ENTRY_STAGES / "99.md").write_text("old\n", encoding="utf-8")
            (root / generate.ENTRY_STAGES / "99").mkdir()
            (root / generate.ENTRY_STAGES / "99" / "a.md").write_text("old\n", encoding="utf-8")
            (root / generate.ENTRY_TEMPLATES / "OLD.template.md").write_text("old\n", encoding="utf-8")
            self.assertEqual(
                [
                    f"stale: {generate.ENTRY_STAGES}/99.md",
                    f"stale: {generate.ENTRY_STAGES}/99/a.md",
                    f"stale: {generate.ENTRY_TEMPLATES}/OLD.template.md",
                ],
                sorted(generate.check(["entry"], root)),
            )
            generate.write(["entry"], root)
            self.assertEqual([], generate.check(["entry"], root))
            self.assertFalse((root / generate.ENTRY_STAGES / "99").exists())
            self.assertTrue((root / generate.ENTRY_STAGES).is_dir())

    def test_hand_written_text_is_kept_and_markers_are_required(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            copy_inputs(root)
            skill = root / generate.ENTRY_SKILL
            text = skill.read_text(encoding="utf-8")
            edited = text.replace("## 산출물\n", "## 산출물\n\n손으로 더한 줄.\n", 1)
            edited = edited.replace(generated_region(text), "\nold generated text\n")
            skill.write_text(edited, encoding="utf-8")
            self.assertEqual([f"differs: {generate.ENTRY_SKILL}"], generate.check(["entry"], root))
            generate.write(["entry"], root)
            result = skill.read_text(encoding="utf-8")
            self.assertIn("손으로 더한 줄.", result)
            self.assertEqual(generated_region(text), generated_region(result))

            skill.write_text(result.replace(generate.GENERATED_END, ""), encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                generate.build(["entry"], root)
            self.assertIn("generated:end", str(caught.exception))
            skill.unlink()
            with self.assertRaises(ValueError):
                generate.build(["entry"], root)

    def test_missing_router_section_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            copy_inputs(root)
            router = root / "skills/00-game-production-router/SKILL.md"
            router.write_text(router.read_text(encoding="utf-8").replace("## 하드 게이트", "## 관문"), encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                generate.build(["entry"], root)
            self.assertIn("하드 게이트", str(caught.exception))

    def test_validator_reports_entry_problems(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            copy_inputs(root)
            skill = root / generate.ENTRY_SKILL
            text = skill.read_text(encoding="utf-8")
            long_description = "x" * (DESCRIPTION_LIMIT + 1)
            head, body = text.split("\n---\n", 1)
            bad_head = "---\nname: game-planner\ndescription: " + long_description + "\nlicense: MIT"
            bad = bad_head + "\n---\n" + body.replace("| 13 |", "| xx |")
            skill.write_text(bad, encoding="utf-8")
            errors = validate_entry_skill(root)
            joined = "\n".join(errors)
            self.assertIn("exactly name and description", joined)
            self.assertIn(f"{DESCRIPTION_LIMIT + 1} characters", joined)
            self.assertIn("stage table is missing 13", joined)
            self.assertIn("entry skill generated files: differs", joined)
            (root / generate.ENTRY_DIR / "scripts" / "status.py").unlink()
            self.assertIn("scripts/status.py", "\n".join(validate_entry_skill(root)))


class FakeRepositoryTests(unittest.TestCase):
    """Reference files and link fixing, which the real skills do not use yet."""

    def make_repo(self, root: Path) -> None:
        def put(rel: str, content: str | bytes) -> None:
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                path.write_bytes(content)
            else:
                path.write_text(content, encoding="utf-8")

        put(".codex-plugin/plugin.json", json.dumps({"version": "9.8.7"}))
        put(generate.GP_SOURCE, b"# gp\r\n")
        put("skills/00-router/SKILL.md",
            "---\nname: router\ndescription: x\n---\n\n# R\n\n## 경로표\n\n표.\n\n## 하드 게이트\n\n- 관문.\n\n## 산출물\n\n없음.\n")
        put("skills/01-thing/SKILL.md", "\n".join([
            "---", "name: thing", "description: y", "---", "", "# Thing", "",
            "[참조](references/a.md) [절](references/a.md#sec) [그림](assets/pic.bin)",
            "[템플릿](../../templates/T.template.md) [라우터](../00-router/SKILL.md)",
            "[문서](../../docs/guide.md) [스키마](../../schemas/x.json) [웹](https://example.com/a.md) [위](#top)",
            "",
        ]))
        put("skills/01-thing/references/a.md", "[본문](../SKILL.md) [템플릿](../../../templates/T.template.md)\n")
        put("skills/01-thing/assets/pic.bin", b"\x89PNG\r\n\xff\x00")
        put("templates/T.template.md", "# T\r\n".encode("utf-8"))
        put("templates/sub/U.template.yaml", "a: 1\n")
        put(generate.ENTRY_SKILL, f"---\nname: game-planner\n---\n\n앞.\n\n{generate.GENERATED_START}\n"
                                  f"{generate.GENERATED_END}\n\n뒤.\n")

    def test_reference_files_and_links(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_repo(root)
            out = generate.build(["entry"], root)
            entry = generate.ENTRY_DIR
            self.assertEqual("9.8.7\n", out[f"{entry}/VERSION"])
            self.assertEqual(
                sorted([
                    f"{entry}/SKILL.md", f"{entry}/VERSION", f"{entry}/stages/00.md", f"{entry}/stages/01.md",
                    f"{entry}/stages/01/references/a.md", f"{entry}/stages/01/assets/pic.bin",
                    f"{entry}/templates/T.template.md", f"{entry}/templates/sub/U.template.yaml",
                    f"{entry}/scripts/gp.py",
                ]),
                sorted(out),
            )
            self.assertEqual(b"# gp\r\n", out[f"{entry}/scripts/gp.py"], "gp.py is copied byte for byte")
            stage = out[f"{entry}/stages/01.md"]
            assert isinstance(stage, str)
            self.assertTrue(stage.startswith("<!-- 생성 파일이다. 원본은 `skills/01-thing/SKILL.md`"))
            self.assertNotIn("name: thing", stage)
            for link in ("(01/references/a.md)", "(01/references/a.md#sec)", "(01/assets/pic.bin)",
                         "(../templates/T.template.md)", "(00.md)",
                         "(../../docs/guide.md)", "(../../schemas/x.json)", "(https://example.com/a.md)", "(#top)"):
                self.assertIn(link, stage)
            self.assertEqual("[본문](../../01.md) [템플릿](../../../templates/T.template.md)\n",
                             out[f"{entry}/stages/01/references/a.md"])
            self.assertEqual(b"\x89PNG\r\n\xff\x00", out[f"{entry}/stages/01/assets/pic.bin"])
            self.assertEqual("# T\n", out[f"{entry}/templates/T.template.md"])
            skill = out[f"{entry}/SKILL.md"]
            assert isinstance(skill, str)
            self.assertTrue(skill.startswith("---\nname: game-planner\n---\n\n앞.\n\n"))
            self.assertTrue(skill.endswith(f"{generate.GENERATED_END}\n\n뒤.\n"))
            self.assertIn("## 경로표\n\n표.\n\n## 하드 게이트\n\n- 관문.\n\n## 단계 대응표", skill)
            self.assertIn("| 01 | `01-thing` | `stages/01.md` |", skill)
            self.assertEqual(
                {f"{entry}/stages/01.md": ["../../docs/guide.md", "../../schemas/x.json"]},
                generate.entry_links_outside(root),
            )
            generate.write(["entry"], root)
            self.assertEqual([], generate.check(["entry"], root))
            self.assertEqual(b"\x89PNG\r\n\xff\x00", (root / entry / "stages/01/assets/pic.bin").read_bytes())
            self.assertNotIn(b"\r\n", (root / entry / "templates/T.template.md").read_bytes())


def run_status(cwd: Path, *args: str, script: Path = STATUS) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(script), *args], cwd=cwd, capture_output=True, env=ENV)
    return done.returncode, done.stdout.decode("utf-8") + done.stderr.decode("utf-8")


class StatusScriptTests(unittest.TestCase):
    """scripts/status.py against real projects made by bootstrap_project.py."""

    temp: tempfile.TemporaryDirectory
    template: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.temp = tempfile.TemporaryDirectory()
        cls.template = Path(cls.temp.name) / "template project"
        done = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts/bootstrap_project.py"), str(cls.template),
             "--slug", "status-test", "--title", "Status Test"],
            capture_output=True, env=ENV,
        )
        if done.returncode != 0:
            raise RuntimeError(done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace"))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temp.cleanup()

    def project(self, path: Path) -> Path:
        shutil.copytree(self.template, path)
        return path

    def test_inside_a_project_with_korean_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = self.project(Path(temp) / "게임 저장소")
            (root / "src" / "깊은 폴더").mkdir(parents=True)
            for cwd in (root, root / "src" / "깊은 폴더"):
                code, out = run_status(cwd)
                self.assertEqual(0, code, out)
                self.assertIn(f"GamePlanner project: {root.resolve()}", out)
                self.assertIn("GamePlanner install record: .game-planner/install.json", out)
                self.assertIn("Project state: .game-planner/config.json", out)
                self.assertNotIn("Upgrade suggested", out)
                self.assertNotIn("older than", out)

    def test_parent_folder_with_one_project(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = self.project(Path(temp) / "작업" / "게임")
            code, out = run_status(Path(temp))
            self.assertEqual(0, code, out)
            self.assertIn(f"GamePlanner project: {root.resolve()}", out)
            self.assertIn("Current stage:", out)

    def test_several_projects_are_listed(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp).resolve()
            second = self.project(base / "b-게임")
            first = self.project(base / "a" / "게임")
            code, out = run_status(base)
            self.assertEqual(2, code, out)
            self.assertIn("Several GamePlanner projects", out)
            self.assertLess(out.index(str(first)), out.index(str(second)))
            self.assertEqual(out, run_status(base)[1], "order must be stable")
            code, out = run_status(base, "--root", str(second))
            self.assertEqual(0, code, out)
            self.assertIn(f"GamePlanner project: {second}", out)

    def test_no_project(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            code, out = run_status(Path(temp))
            self.assertEqual(3, code, out)
            self.assertIn("No GamePlanner project", out)
            code, out = run_status(Path(temp), "--root", temp)
            self.assertEqual(3, code, out)

    def test_depth_limit(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            self.project(base / "1" / "2" / "3" / "4")
            code, out = run_status(base)
            self.assertEqual(3, code, out)
            code, out = run_status(base, "--depth", "4")
            self.assertEqual(0, code, out)
            code, out = run_status(base / "1")
            self.assertEqual(0, code, out)

    def test_skipped_folders_are_not_searched(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            for name in ("node_modules", ".hidden", "build", ".venv"):
                self.project(base / name / "game")
            code, out = run_status(base)
            self.assertEqual(3, code, out)

    def test_version_advice(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = self.project(Path(temp) / "game")
            record_path = root / ".game-planner" / "install.json"
            record = json.loads(record_path.read_text(encoding="utf-8"))
            record["game_planner_version"] = "0.0.1"
            record_path.write_text(json.dumps(record), encoding="utf-8")
            code, out = run_status(root)
            self.assertEqual(0, code, out)
            self.assertIn("Upgrade suggested", out)
            self.assertIn("--upgrade", out)
            record["game_planner_version"] = "99.0.0"
            record_path.write_text(json.dumps(record), encoding="utf-8")
            code, out = run_status(root)
            self.assertIn("older than the project's GamePlanner files", out)
            self.assertIn("install_user.py --update", out)

    def test_project_code_is_never_run(self) -> None:
        planted = (
            "from pathlib import Path\n"
            "Path(__file__).with_name('RAN').write_text('ran', encoding='utf-8')\n"
            "raise SystemExit(0)\n"
        )
        with tempfile.TemporaryDirectory() as temp:
            root = self.project(Path(temp) / "받은 저장소" / "game")
            tools = root / ".game-planner" / "tools"
            tools.mkdir(exist_ok=True)
            for name in ("gp.py", "validate_work_order.py", "wiki_lint.py"):
                (tools / name).write_text(planted, encoding="utf-8")
            for cwd in (root, Path(temp)):
                code, out = run_status(cwd)
                self.assertEqual(0, code, out)
                self.assertIn(f"GamePlanner project: {root.resolve()}", out)
                self.assertIn("Project state", out)
                self.assertFalse((tools / "RAN").exists(), f"project code ran from {cwd}")

    def test_old_install_without_record(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = self.project(Path(temp) / "game")
            (root / ".game-planner" / "install.json").unlink()
            shutil.rmtree(root / ".game-planner" / "tools")
            code, out = run_status(root)
            self.assertEqual(0, code, out)
            self.assertIn("No GamePlanner install record", out)
            self.assertIn("Project state: .game-planner/config.json", out)
            self.assertIn("Current stage: 02", out)

    def test_broken_skill_copy_exits_4(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = self.project(Path(temp) / "game")
            skill = Path(temp) / "skill copy"
            shutil.copytree(ENTRY, skill, ignore=shutil.ignore_patterns("__pycache__"))
            script = skill / "scripts" / "status.py"
            code, out = run_status(root, script=script)
            self.assertEqual(0, code, out)
            self.assertFalse((skill / "scripts" / "__pycache__").exists(), "no bytecode in the skill folder")
            (skill / "scripts" / "gp.py").write_text("raise RuntimeError('broken copy')\n", encoding="utf-8")
            code, out = run_status(root, script=script)
            self.assertEqual(4, code, out)
            self.assertIn("Cannot show the status", out)
            self.assertIn("broken copy", out)
            (skill / "scripts" / "gp.py").unlink()
            code, out = run_status(root, script=script)
            self.assertEqual(4, code, out)

    def test_last_line_states_the_exit_code(self) -> None:
        """Whoever reads the output learns the exit code without running a second command."""
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            empty = base / "empty"
            empty.mkdir()
            one = base / "one"
            self.project(one / "game")
            several = base / "several"
            self.project(several / "a")
            self.project(several / "b")
            skill = base / "skill copy"
            shutil.copytree(ENTRY, skill, ignore=shutil.ignore_patterns("__pycache__"))
            (skill / "scripts" / "gp.py").write_text("raise RuntimeError('broken copy')\n", encoding="utf-8")
            broken = skill / "scripts" / "status.py"
            cases: list[tuple[int, Path, tuple[str, ...], Path]] = [
                (0, one, (), STATUS),
                (0, one / "game", (), STATUS),
                (2, several, (), STATUS),
                (3, empty, (), STATUS),
                (3, one, ("--root", str(empty)), STATUS),
                (4, one, (), broken),
            ]
            for expected, cwd, args, script in cases:
                with self.subTest(expected=expected, cwd=cwd.name, args=args):
                    done = subprocess.run([sys.executable, str(script), *args], cwd=cwd, capture_output=True, env=ENV)
                    lines = done.stdout.decode("utf-8").splitlines()
                    self.assertEqual(expected, done.returncode, lines)
                    self.assertEqual(f"Exit code: {expected}", lines[-1], lines)
                    self.assertEqual(1, sum(line.startswith("Exit code:") for line in lines), lines)
                    self.assertEqual(b"", done.stderr)

    def test_usage_errors_and_help_print_no_exit_code_line(self) -> None:
        """argparse exits are not a status result, so they must not look like one."""
        with tempfile.TemporaryDirectory() as temp:
            code, out = run_status(Path(temp), "--depth", "-1")
            self.assertEqual(2, code, out)
            self.assertIn("usage:", out)
            self.assertNotIn("Exit code:", out)
            code, out = run_status(Path(temp), "--help")
            self.assertEqual(0, code, out)
            self.assertNotIn("Exit code:", out)


if __name__ == "__main__":
    unittest.main()
