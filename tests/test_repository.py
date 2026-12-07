from pathlib import Path
import json
import shutil
import tempfile
import unittest

from scripts.tool_adapters import TOOL_DATA_PATH
from scripts.validate_repository import EXPECTED_STAGES, UPSTREAM_LOCK, validate_repository, validate_tool_names

REPO_ROOT = Path(__file__).resolve().parents[1]


class ToolNameTests(unittest.TestCase):
    """Skills, templates and the entry skill name no single tool (plan item 1-4 ②)."""

    def make_repo(self, files: dict[str, str]) -> Path:
        root = Path(self._temp.name)
        (root / TOOL_DATA_PATH).parent.mkdir(parents=True)
        shutil.copyfile(REPO_ROOT / TOOL_DATA_PATH, root / TOOL_DATA_PATH)
        lock = {"upstreams": [
            {"id": "a", "repository": "someone/sprite-forge-codex-skill", "url": "https://github.com/someone/x"},
            {"id": "b", "url": "https://github.com/other/claude-helpers.git"},
        ]}
        files = {UPSTREAM_LOCK: json.dumps(lock), **files}
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        return root

    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)

    def test_tool_name_in_skill_body_fails_with_location(self) -> None:
        root = self.make_repo({"skills/05-x/SKILL.md": "# X\n\n둘째 줄\nClaude Code에서 실행한다.\n"})
        errors = validate_tool_names(root)
        self.assertEqual(1, len(errors), errors)
        self.assertTrue(errors[0].startswith("skills/05-x/SKILL.md:4: tool-specific name 'Claude Code'"), errors)
        self.assertIn("adapters/tools.json", errors[0])

    def test_tool_only_path_fails(self) -> None:
        root = self.make_repo({"skills/05-x/references/a.md": "설정은 `.gemini/settings.json`에 둔다.\n"})
        errors = validate_tool_names(root)
        self.assertEqual(["'.gemini/'"], [e.split("name ", 1)[1].split(" ", 1)[0] for e in errors])

    def test_entry_stages_and_templates_are_checked(self) -> None:
        root = self.make_repo({
            "entry/game-planner/stages/03.md": "codex exec로 돌린다.\n",
            "templates/X.template.md": "Antigravity 전용\n",
            "entry/game-planner/SKILL.md": "agy -p\n",
        })
        found = sorted(e.split(":", 1)[0] for e in validate_tool_names(root))
        self.assertEqual(["entry/game-planner/SKILL.md", "entry/game-planner/stages/03.md", "templates/X.template.md"],
                         found)

    def test_allowed_text_passes(self) -> None:
        root = self.make_repo({
            "skills/10-x/SKILL.md": "`someone/sprite-forge-codex-skill`과 <https://github.com/other/claude-helpers>를 쓴다.\n",
            "skills/11-x/SKILL.md": "`AGENTS.md`와 `.agents/skills/`를 읽는다. magyar, agyrate.\n",
            "templates/CLAUDE_BLOCK.template.md": "Claude Code는 `.claude/`를 읽는다.\n",
            "entry/game-planner/templates/GEMINI_BLOCK.template.md": "Gemini CLI\n",
            "entry/game-planner/scripts/status.py": "# codex\n",
            "docs/x.md": "Codex\n",
            "skills/12-x/image.bin": "",
        })
        (root / "skills/12-x/image.bin").write_bytes(b"\xff\xfeCodex")
        self.assertEqual([], validate_tool_names(root))

    def test_real_repository_passes(self) -> None:
        self.assertEqual([], validate_tool_names(REPO_ROOT))


class RepositoryValidationTests(unittest.TestCase):
    def test_repository_contracts(self) -> None:
        root = Path(__file__).resolve().parents[1]
        self.assertEqual([], validate_repository(root))
        self.assertEqual(20, len(EXPECTED_STAGES))


def section(text: str, heading: str) -> str:
    """Return the body of a `## ` section up to the next `## ` heading."""
    start = text.index(f"\n{heading}\n") + len(heading) + 2
    end = text.find("\n## ", start)
    return text[start:] if end == -1 else text[start:end]


class RouterTests(unittest.TestCase):
    ROUTER = Path(__file__).resolve().parents[1] / "skills/00-game-production-router/SKILL.md"
    ROUTES = ["새 게임", "기획서 인수", "기능 추가", "한 줄 버그 수정", "자산 일괄 제작", "밸런스 조정", "배포", "사고 대응"]

    def setUp(self) -> None:
        self.text = self.ROUTER.read_text(encoding="utf-8")

    def test_route_table_and_hard_gates_are_sections(self) -> None:
        for heading in ("## 경로표", "## 하드 게이트"):
            self.assertEqual(1, self.text.splitlines().count(heading), heading)

    def test_route_table_has_the_required_routes_and_scales(self) -> None:
        table = section(self.text, "## 경로표")
        rows = [line for line in table.splitlines() if line.startswith("| ")]
        self.assertIn("| 요청 유형 | `lite` | `standard` | `full` |", rows)
        names = [row.split("|")[1].strip() for row in rows]
        for route in self.ROUTES:
            self.assertIn(route, names)
        for scale in ("`lite`", "`standard`", "`full`", "`profile`"):
            self.assertIn(scale, table)

    def test_status_screen_is_the_first_step(self) -> None:
        steps = section(self.text, "## 절차")
        first = next(line for line in steps.splitlines() if line.startswith("1. "))
        self.assertIn("gp.py status", first)

    def test_intake_gate_survives(self) -> None:
        gates = section(self.text, "## 하드 게이트")
        self.assertIn("기획서는 `02`의 `INTAKE`를 거쳐야 계약이 된다", gates)
        self.assertIn("`state.contract_status`가 `approved`", gates)
        self.assertIn("`15-game-verification-gate` 없이 완료를 주장하지 않는다", gates)

    def test_router_names_no_single_tool(self) -> None:
        lowered = self.text.lower()
        for word in ("claude", "codex", "gemini", "antigravity", "agy", ".agent/"):
            self.assertNotIn(word, lowered)


if __name__ == "__main__":
    unittest.main()
