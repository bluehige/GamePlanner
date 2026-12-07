from pathlib import Path
import unittest

from scripts.validate_repository import EXPECTED_STAGES, validate_repository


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
