from pathlib import Path
import json
import re
import shutil
import tempfile
import unittest

from scripts.wiki_lint import ALLOWED_SEVERITIES, ALLOWED_STATUSES, INCIDENT_ID, lint_wiki

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_WIKI = REPO_ROOT / "examples/tactical-dungeon/.game-wiki"
EXAMPLE_INCIDENT = "INC-2026-0001-ui-removed-building-link.md"


class WikiLintTests(unittest.TestCase):
    def test_example_wiki_is_valid(self) -> None:
        root = Path(__file__).resolve().parents[1]
        wiki = root / "examples/tactical-dungeon/.game-wiki"
        self.assertEqual([], lint_wiki(wiki))

    def test_missing_structure_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            errors = lint_wiki(Path(temp))
            self.assertTrue(any("SCHEMA.md" in error for error in errors))
            self.assertTrue(any("incidents/" in error for error in errors))

    def test_incident_rules_report_each_problem(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            wiki = Path(temp) / "위키"
            shutil.copytree(EXAMPLE_WIKI, wiki)
            incidents = wiki / "incidents"
            valid = (incidents / EXAMPLE_INCIDENT).read_text(encoding="utf-8")
            (incidents / "INC-2026-0001-copy.md").write_text(valid, encoding="utf-8")
            no_result = valid.replace("INC-2026-0001", "INC-2026-0002").replace("- 결과: PASS", "- 메모: 없음")
            (incidents / "INC-2026-0002-no-result.md").write_text(no_result, encoding="utf-8")
            broken = "---\nincident_id: INC-26-1\nstatus: unknown\nseverity: huge\noccurred_at: 2026/07/29\n---\n\n## 요청과 해석\n"
            (incidents / "사고-잘못된.md").write_text(broken, encoding="utf-8")
            (incidents / "_draft.md").write_text("templates and drafts start with _\n", encoding="utf-8")
            errors = lint_wiki(wiki)
            expected = [
                "duplicate incident_id INC-2026-0001",
                "INC-2026-0002-no-result.md: terminal incident requires verification result",
                "사고-잘못된.md: missing frontmatter title",
                "invalid incident_id INC-26-1",
                "filename must start with INC-26-1",
                "invalid status unknown",
                "invalid severity huge",
                "occurred_at must be YYYY-MM-DD",
                "missing heading '## 근본 원인'",
            ]
            for needle in expected:
                self.assertTrue(any(needle in error for error in errors), (needle, errors))
            self.assertFalse(any("_draft.md" in error for error in errors), errors)

    def test_incident_schema_matches_the_lint_rules(self) -> None:
        schema = json.loads((REPO_ROOT / "schemas/incident.schema.json").read_text(encoding="utf-8"))
        properties = schema["properties"]
        self.assertEqual(set(properties["status"]["enum"]), ALLOWED_STATUSES)
        self.assertEqual(set(properties["severity"]["enum"]), ALLOWED_SEVERITIES)
        for sample in ("INC-2026-0001", "INC-26-1", "inc-2026-0001", "INC-2026-00011"):
            self.assertEqual(bool(re.match(properties["incident_id"]["pattern"], sample)), bool(INCIDENT_ID.match(sample)))
        with tempfile.TemporaryDirectory() as temp:
            wiki = Path(temp) / "wiki"
            shutil.copytree(EXAMPLE_WIKI, wiki)
            (wiki / "incidents/INC-2026-0009-empty.md").write_text("---\nnote: none\n---\n", encoding="utf-8")
            errors = lint_wiki(wiki)
            for field in schema["required"]:
                self.assertTrue(any(f"missing frontmatter {field}" in error for error in errors), (field, errors))


if __name__ == "__main__":
    unittest.main()
