from pathlib import Path
import contextlib
import io
import json
import re
import shutil
import tempfile
import unittest

from scripts import generate
from scripts.tool_adapters import (
    CELL_KEYS,
    TOOL_DATA_PATH,
    fact_data,
    fact_ids,
    load_tool_data,
    tool_ids,
    validate_tool_data,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def copy_inputs(target: Path) -> None:
    """Copy only what the generator reads and writes into a temporary repository."""
    for rel in (TOOL_DATA_PATH, generate.TOOL_ADAPTERS_DOC, ".codex-plugin/plugin.json", generate.GP_SOURCE):
        (target / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_ROOT / rel, target / rel)
    for rel in ("skills", "templates", generate.ENTRY_DIR):
        shutil.copytree(REPO_ROOT / rel, target / rel, ignore=shutil.ignore_patterns("__pycache__"))


def run_quiet(argv: list[str]) -> int:
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return generate.main(argv)


class ToolDataShapeTests(unittest.TestCase):
    def test_every_tool_has_every_fact_cell(self) -> None:
        data = load_tool_data(REPO_ROOT)
        self.assertEqual(["codex", "claude", "antigravity", "gemini"], tool_ids(data))
        for tool in tool_ids(data):
            for fact in fact_ids(data):
                cell = data["tools"][tool]["facts"][fact]
                for key in CELL_KEYS:
                    self.assertIsInstance(cell.get(key), str, f"{tool}.{fact}.{key}")
                    self.assertTrue(cell[key], f"{tool}.{fact}.{key}")
                self.assertRegex(cell["checked"], DATE, f"{tool}.{fact}.checked")

    def test_required_data_values(self) -> None:
        data = load_tool_data(REPO_ROOT)
        self.assertEqual(
            {
                "codex": "~/.agents/skills",
                "claude": "~/.claude/skills",
                "antigravity": "~/.gemini/config/skills",
                "gemini": "~/.agents/skills",
            },
            {tool: fact_data(data, tool, "skills_user") for tool in tool_ids(data)},
        )
        for tool in tool_ids(data):
            self.assertIsInstance(fact_data(data, tool, "skills_project"), str, tool)
            self.assertIn(fact_data(data, tool, "reads_agents_md"), (True, False, None), tool)
            self.assertIn("data", data["tools"][tool]["facts"]["reads_agents_md"], tool)
        self.assertEqual([".claude/", ".codex/", ".gemini/", ".agent/"], data["tool_only_paths"])
        self.assertEqual(["AGENTS.md", ".agents/"], data["shared_names"])

    def test_shape_errors_are_reported(self) -> None:
        data = json.loads((REPO_ROOT / TOOL_DATA_PATH).read_text(encoding="utf-8"))
        del data["tools"]["claude"]["facts"]["headless"]["source"]
        data["tools"]["gemini"]["facts"]["headless"]["checked"] = "2026/11/30"
        del data["tools"]["codex"]["facts"]["skills_user"]["data"]
        errors = validate_tool_data(data)
        self.assertIn("tools.claude.facts.headless.source must be a non-empty string", errors)
        self.assertTrue(any("tools.gemini.facts.headless.checked" in e for e in errors))
        self.assertIn("tools.codex.facts.skills_user.data is required", errors)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / TOOL_DATA_PATH
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                load_tool_data(temp)
            self.assertIn("headless.source", str(caught.exception))


class GenerateTests(unittest.TestCase):
    def test_committed_doc_matches_generated(self) -> None:
        outputs = generate.build(list(generate.TARGETS), REPO_ROOT)
        content = outputs[generate.TOOL_ADAPTERS_DOC]
        committed = (REPO_ROOT / generate.TOOL_ADAPTERS_DOC).read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertEqual(committed, content)
        self.assertEqual([], generate.check(list(generate.TARGETS), REPO_ROOT))
        self.assertEqual(outputs, generate.build(list(generate.TARGETS), REPO_ROOT))

    def test_check_fails_when_doc_is_edited(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            copy_inputs(root)
            self.assertEqual(0, run_quiet(["all", "--check", "--root", str(root)]))
            doc = root / generate.TOOL_ADAPTERS_DOC
            with open(doc, "a", encoding="utf-8", newline="\n") as handle:
                handle.write("hand edit\n")
            before = doc.read_bytes()
            self.assertEqual(1, run_quiet(["all", "--check", "--root", str(root)]))
            self.assertEqual(before, doc.read_bytes(), "--check must not write")
            self.assertEqual(["differs: docs/08_TOOL_ADAPTERS.md"], generate.check(["tool-adapters"], root))
            self.assertEqual(0, run_quiet(["tool-adapters", "--root", str(root)]))
            self.assertEqual(0, run_quiet(["all", "--check", "--root", str(root)]))

    def test_check_ignores_crlf_and_reports_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            copy_inputs(root)
            doc = root / generate.TOOL_ADAPTERS_DOC
            doc.write_bytes(doc.read_bytes().replace(b"\n", b"\r\n"))
            self.assertEqual([], generate.check(["tool-adapters"], root))
            doc.unlink()
            self.assertEqual(["missing: docs/08_TOOL_ADAPTERS.md"], generate.check(["tool-adapters"], root))

    def test_owned_dirs_report_stale_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            copy_inputs(root)
            (root / "docs" / "old.md").write_text("old\n", encoding="utf-8")
            original = dict(generate.OWNED_DIRS)
            try:
                generate.OWNED_DIRS["tool-adapters"] = ["docs"]
                self.assertEqual(["stale: docs/old.md"], generate.check(["tool-adapters"], root))
            finally:
                generate.OWNED_DIRS.clear()
                generate.OWNED_DIRS.update(original)


if __name__ == "__main__":
    unittest.main()
