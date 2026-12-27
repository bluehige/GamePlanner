import json
import os
import re
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import gp
from tests.test_gp import EXAMPLE_WORK_ORDER, REPO_ROOT, call, install
from tests.test_safety import make_junction

RECORDS = "docs/game-planner"


def put(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def add_order(root: Path, number: int, **changes) -> str:
    data = json.loads(EXAMPLE_WORK_ORDER.read_text(encoding="utf-8"))
    data.update({"work_order_id": f"WO-2026-{number:04d}", "risk_tier": "medium"}, **changes)
    put(root, f"{RECORDS}/work-orders/WO-2026-{number:04d}.json", json.dumps(data, ensure_ascii=False))
    return data["work_order_id"]


def set_state(root: Path, **state) -> None:
    path = root / gp.CONFIG_FILE
    config = json.loads(path.read_text(encoding="utf-8"))
    config["state"].update(state)
    path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")


class FillerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.order = json.loads(EXAMPLE_WORK_ORDER.read_text(encoding="utf-8"))

    def test_filler_is_refused_in_required_fields(self) -> None:
        for text in ("x", "ㅌㅌㅌ", "...", "TBD", "TODO: 나중에 작성", "미정", "정상 동작.", "<goal>", "{{goal}}"):
            for field in ("acceptance_criteria", "verification", "out_of_scope"):
                with self.subTest(text=text, field=field):
                    errors = gp.validate_work_order({**self.order, field: [text]})
                    self.assertEqual(1, len(errors), errors)
                    self.assertIn(f"{field}[0] is filler text", errors[0])

    def test_short_real_text_passes(self) -> None:
        for text in ("전투 공식", "HP 0", "저장", "정상 동작: 60프레임 유지", "TODO 목록 화면"):
            with self.subTest(text=text):
                self.assertEqual([], gp.validate_work_order({**self.order, "acceptance_criteria": [text]}))

    def test_optional_lists_may_say_none(self) -> None:
        self.assertEqual([], gp.validate_work_order({**self.order, "assumptions": ["없음"]}))

    def test_wrong_types_are_errors_not_tracebacks(self) -> None:
        errors = gp.validate_work_order({**self.order, "in_scope": None, "out_of_scope": 3, "risk_tier": ["high"]})
        self.assertTrue(any("risk_tier" in error for error in errors))
        self.assertTrue(any("in_scope" in error for error in errors))


class RecordCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = install(Path(temp.name))

    def warnings(self) -> str:
        return "\n".join(gp.read_records(self.root)["warnings"])

    def test_a_new_project_has_no_warnings(self) -> None:
        code, out = call(gp.main, "check", "--root", str(self.root), "--strict")
        self.assertEqual(0, code, out)
        self.assertIn("no warnings", out)

    def test_stage_and_contract_that_contradict_the_records(self) -> None:
        add_order(self.root, 1, risk_tier="prototype")
        self.assertNotIn("mismatch", self.warnings())
        add_order(self.root, 2)
        self.assertIn("Stage mismatch", self.warnings())
        self.assertIn("Contract mismatch", self.warnings())
        set_state(self.root, current_stage="06", contract_status="approved")
        self.assertNotIn("mismatch", self.warnings())

    def test_missing_impact_and_verification(self) -> None:
        for number in (1, 2, 3):
            add_order(self.root, number)
        add_order(self.root, 4, risk_tier="low")
        put(self.root, f"{RECORDS}/impacts/IMPACT-WO-2026-0001.md", "# 영향")
        put(self.root, f"{RECORDS}/impacts/shared.md", "# 묶음\n- WO-2026-0002\n")
        put(self.root, f"{RECORDS}/verification/WO-2026-0001/VERDICT.md", "PASS")
        text = self.warnings()
        self.assertIn("No impact analysis found for 1 of 3 medium/high Work Order(s): WO-2026-0003", text)
        self.assertIn("No verification record found for 3 of 4", text)

    def test_a_mention_deep_in_a_record_does_not_count(self) -> None:
        add_order(self.root, 1)
        put(self.root, f"{RECORDS}/impacts/other.md", "가" * gp.RECORD_HEAD + "WO-2026-0001")
        self.assertIn("No impact analysis found for 1 of 1", self.warnings())

    def test_only_a_person_counts_as_played(self) -> None:
        for number in (1, 2, 3):
            add_order(self.root, number)
        self.assertIn("Not yet played by a person", self.warnings())
        template = (REPO_ROOT / "templates/PLAY_RECORD.template.md").read_text(encoding="utf-8")
        record = ".game-wiki/playtests/PT-2026-1227-A.md"
        put(self.root, f"{RECORDS}/playtests/T1/TEST_PLAN.md", "# 계획")
        for name in (None, "", "AI", "자동 실행", "agent bot"):
            text = template if name is None else re.sub(r"Played by:.*", f"Played by: {name}", template)
            put(self.root, record, text)
            with self.subTest(name=name):
                self.assertIn("Not yet played by a person", self.warnings())
        for name in ("민지", "Aiden"):
            put(self.root, record, re.sub(r"Played by:.*", f"Played by: {name}", template))
            with self.subTest(name=name):
                self.assertNotIn("Not yet played", self.warnings())
        put(self.root, record, "# 옛 기록\n\n누가 했는지 적지 않은 기록")
        self.assertNotIn("Not yet played", self.warnings())
        self.assertEqual(1, gp.read_records(self.root)["plays"]["not stated"])

    def test_large_state_warns_in_check_and_lint_without_failing(self) -> None:
        state = self.root / ".game-wiki/current-state.md"
        state.write_text("가" * gp.STATE_CHAR_LIMIT, encoding="utf-8")
        self.assertEqual("", self.warnings())
        state.write_text("- 줄\n" * (gp.STATE_LINE_LIMIT + 1), encoding="utf-8")
        self.assertIn("current-state.md is", self.warnings())
        code, out = call(gp.main, "wiki-lint", str(self.root / ".game-wiki"))
        self.assertEqual(0, code, out)
        self.assertIn("Warning: current-state.md", out)

    def test_exit_codes_and_status(self) -> None:
        add_order(self.root, 1, acceptance_criteria=["x"])
        code, out = call(gp.main, "check", "--root", str(self.root))
        self.assertEqual(0, code, out)
        self.assertIn("does not pass validation", out)
        self.assertEqual(1, call(gp.main, "check", "--root", str(self.root), "--strict")[0])
        code, out = call(gp.main, "status", "--root", str(self.root))
        self.assertEqual(0, code, out)
        self.assertIn("Record warnings", out)
        self.assertEqual(2, call(gp.main, "check", "--root", str(self.root.parent))[0])

    def test_hostile_records_do_not_crash_or_reach_the_screen_raw(self) -> None:
        folder = f"{RECORDS}/work-orders"
        put(self.root, f"{folder}/broken.json", "{")
        put(self.root, f"{folder}/list.json", "[]")
        put(self.root, f"{folder}/deep.json", "[" * 100000)
        put(self.root, f"{folder}/odd.json", json.dumps({"work_order_id": ["a"], "risk_tier": {}, "in_scope": 1}))
        add_order(self.root, 9, acceptance_criteria=["TODO \x1b[2J"])
        set_state(self.root, current_stage=["04"], contract_status="\x1b[2J")
        code, out = call(gp.main, "check", "--root", str(self.root))
        self.assertEqual(0, code, out)
        self.assertNotIn("\x1b", out)

    def test_links_are_not_followed(self) -> None:
        outside = self.root.parent / "밖"
        put(outside, "PT-1.md", "Played by: 민지")
        link = self.root / ".game-wiki/playtests/link"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError as exc:
            if os.name != "nt" or not make_junction(link, outside):
                self.skipTest(f"cannot create a link: {exc}")
        self.assertTrue((link / "PT-1.md").is_file())
        self.assertEqual(0, gp.read_records(self.root)["plays"]["person"])


# A stand-in for Godot: it prints and exits as the step's text file says, so CI needs no engine.
FAKE = '''import pathlib, sys, time
here = pathlib.Path(__file__).parent
args = sys.argv[1:]
if "--version" in args: step = "version"
elif "--import" in args: step = "import"
elif "--export-release" in args: step = "export"
elif "--quit-after" in args: step = "scene"
elif "compile_check" in " ".join(args): step = "compile"
else: step = "test"
default = {"compile": "GAMEPLANNER_SCRIPTS checked=3 broken=0", "test": "Results: 4 passed, 0 failed"}.get(step, "fine")
answer = here / (step + ".txt")
text = answer.read_text(encoding="utf-8") if answer.exists() else default
if text.startswith("ONCE "): answer.unlink()
if text == "HANG": time.sleep(60)
if step == "export" and text != "NOFILE": pathlib.Path(args[-1]).write_text("game")
if text == "CLOCK": text = str(time.time_ns())
if step == "test" and "--fixed-fps" not in args: text = "ERROR: no fixed frame rate"
print(text)
sys.exit(1 if text.startswith("EXIT1") else 0)
'''


class GodotCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.project = self.temp / "게임"
        put(self.project, "project.godot", '[application]\nrun/main_scene="res://main.tscn"\n')
        put(self.project, "export_presets.cfg",
            '[preset.0]\n\nname="Web"\nexport_path="build/web/index.html"\n\n[preset.0.options]\n')
        put(self.temp, "engine/fake.py", FAKE)
        if os.name == "nt":
            self.engine = self.temp / "engine/godot.cmd"
            self.engine.write_text(f'@"{sys.executable}" "%~dp0fake.py" %*\n', encoding="mbcs")
        else:
            self.engine = self.temp / "engine/godot"
            self.engine.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$(dirname "$0")/fake.py" "$@"\n')
            self.engine.chmod(self.engine.stat().st_mode | stat.S_IXUSR)

    def run_check(self, *extra: str) -> tuple[int, str]:
        return call(gp.main, "godot-check", str(self.project), "--godot", str(self.engine), *extra)

    def test_pass_names_what_was_not_checked(self) -> None:
        code, out = self.run_check()
        self.assertEqual(0, code, out)
        for text in ("tests (no --test)", "export (no --export)", "play by a person"):
            self.assertIn(text, out)
        code, out = self.run_check("--test", "res://t.gd", "--export", "Web")
        self.assertEqual(0, code, out)
        self.assertNotIn("no --test", out)
        self.assertFalse((self.project / "build").exists())

    def test_failures_hidden_behind_exit_code_zero(self) -> None:
        cases = {
            "import": "ERROR: Failed to load script", "scene": "SCRIPT ERROR: Invalid call", "test": "No test cases found",
            "compile": "BROKEN res://a.gd\nGAMEPLANNER_SCRIPTS checked=3 broken=1", "export": "NOFILE",
        }
        for step, text in cases.items():
            with self.subTest(step=step):
                put(self.temp, f"engine/{step}.txt", text)
                code, out = self.run_check("--test", "res://t.gd", "--export", "Web")
                self.assertEqual(1, code, out)
                self.assertIn("Godot check FAIL at", out)
                (self.temp / f"engine/{step}.txt").unlink()

    def test_shader_error_exit_code_and_known_noise(self) -> None:
        put(self.temp, "engine/scene.txt", "\x1b[31mSHADER ERROR: bad token")
        self.assertEqual(1, self.run_check()[0])
        put(self.temp, "engine/scene.txt", "ERROR: 3 resources still in use at exit (run with --verbose)")
        self.assertEqual(0, self.run_check()[0])
        put(self.temp, "engine/scene.txt", "EXIT1")
        self.assertIn("exit code 1", self.run_check()[1])

    def test_errors_of_the_first_import_only_are_not_a_failure(self) -> None:
        put(self.temp, "engine/import.txt", "ONCE \nERROR: not imported yet")
        code, out = self.run_check()
        self.assertEqual(0, code, out)
        self.assertIn("clean on the second run", out)

    def test_a_step_that_hangs_is_stopped(self) -> None:
        put(self.temp, "engine/import.txt", "HANG")
        code, out = self.run_check("--timeout", "3")
        self.assertEqual(1, code, out)
        self.assertIn("no exit within 3 seconds", out)

    def test_twice_fails_when_a_test_does_not_repeat(self) -> None:
        code, out = self.run_check("--test", "res://t.gd", "--twice")
        self.assertEqual(0, code, out)
        self.assertIn("same output twice", out)
        put(self.temp, "engine/test.txt", "CLOCK")
        code, out = self.run_check("--test", "res://t.gd")
        self.assertEqual(0, code, out)
        self.assertIn("no --twice", out)
        code, out = self.run_check("--test", "res://t.gd", "--twice")
        self.assertEqual(1, code, out)
        self.assertIn("the second run printed something else: ".split(":")[0], out)
        self.assertEqual(2, self.run_check("--twice")[0])

    def test_repeatability_hints_point_at_lines_and_do_not_fail(self) -> None:
        put(self.project, "a.gd", """extends Node
# randi() in a comment
var text := "randf() # not code"
var ids: Array[StringName] = []
var names: Array[String] = []
var rng := RandomNumberGenerator.new()
func randi_range(a, b): return a
func go():
	rng.randi()
	names.sort()
	ids.sort()
	names.shuffle()
	var x = randf()
""")
        put(self.project, "addons/other/b.gd", "var x = randi()\n")
        put(self.project, "run.sh", """# godot --headless --script a.gd
godot --headless --import
godot --headless --fixed-fps 60 --script a.gd
godot --headless \\
  --path . \\
  -s a.gd
godot --headless --quit-after 9
""")
        notes = gp.repeat_notes(self.project)
        self.assertEqual(["a.gd:11", "a.gd:12", "a.gd:13", "run.sh:4", "run.sh:7"],
                         [note.split(": ")[0] for note in notes])
        code, out = self.run_check()
        self.assertEqual(0, code, out)
        self.assertIn("Repeatability hints (5;", out)

    def test_cannot_start(self) -> None:
        self.assertEqual(2, self.run_check("--export", "없는 프리셋")[0])
        self.assertEqual(2, call(gp.main, "godot-check", str(self.temp), "--godot", str(self.engine))[0])
        self.assertEqual(2, call(gp.main, "godot-check", str(self.project), "--godot", str(self.temp / "none"))[0])

    def test_an_engine_inside_the_project_is_not_picked_from_path(self) -> None:
        inside = self.project / "godot.exe"
        with mock.patch.dict(os.environ), mock.patch.object(gp.shutil, "which", return_value=str(inside)):
            os.environ.pop("GODOT", None)
            self.assertIsNone(gp.find_godot(None, self.project.resolve())[0])


if __name__ == "__main__":
    unittest.main()
